/* =====================================================================
   Reconciliation checks for the SYNTHETIC demo schema.
   Every row returned should show Result = 'PASS'.
   ===================================================================== */
USE FinanceAnalytics;
GO
SET NOCOUNT ON;

DECLARE @r TABLE (CheckName NVARCHAR(120), Failures INT, Detail NVARCHAR(200));

-- 1. ARR bridge: Closing = Opening + New + Expansion - Contraction - Churn
INSERT @r SELECT N'ARR bridge closes within every row', COUNT(*), N'rows where bridge does not reconcile'
FROM demo.RecurringRevenue
WHERE ClosingARR <> OpeningARR + NewBusinessARR + ExpansionARR - ContractionARR - ChurnedARR;

-- 2. ARR continuity: Opening(t) = Closing(t-1) for every cell in a continuous scenario run
;WITH s AS (
    SELECT r.*, d.[Date], LAG(r.ClosingARR) OVER (PARTITION BY r.ScenarioKey, r.RegionKey, r.ProductKey, r.SegmentKey ORDER BY r.DateKey) AS PrevClosing,
           LAG(r.ClosingCustomers) OVER (PARTITION BY r.ScenarioKey, r.RegionKey, r.ProductKey, r.SegmentKey ORDER BY r.DateKey) AS PrevCust
    FROM demo.RecurringRevenue r JOIN demo.[Date] d ON d.DateKey = r.DateKey)
INSERT @r SELECT N'ARR opening = prior closing', COUNT(*), N'cells with a gap in the ARR roll' FROM s WHERE PrevClosing IS NOT NULL AND OpeningARR <> PrevClosing;
;WITH s AS (
    SELECT r.*, LAG(r.ClosingCustomers) OVER (PARTITION BY r.ScenarioKey, r.RegionKey, r.ProductKey, r.SegmentKey ORDER BY r.DateKey) AS PrevCust
    FROM demo.RecurringRevenue r)
INSERT @r SELECT N'Customers opening = prior closing', COUNT(*), N'cells with a gap in the customer roll' FROM s WHERE PrevCust IS NOT NULL AND OpeningCustomers <> PrevCust;
INSERT @r SELECT N'Customer bridge closes', COUNT(*), N'' FROM demo.RecurringRevenue WHERE ClosingCustomers <> OpeningCustomers + NewCustomers - ChurnedCustomers;
INSERT @r SELECT N'No negative ARR or customers', COUNT(*), N'' FROM demo.RecurringRevenue WHERE ClosingARR < 0 OR ClosingCustomers < 0;

-- 3. Forecast starts exactly where actuals end
INSERT @r
SELECT N'Forecast opening ARR = last actual closing ARR (' + sc.Scenario + N')', CASE WHEN f.Opening = a.Closing THEN 0 ELSE 1 END, N''
FROM (SELECT ScenarioKey, SUM(OpeningARR) Opening FROM demo.RecurringRevenue WHERE DateKey = 20261031 GROUP BY ScenarioKey) f
JOIN demo.Scenario sc ON sc.ScenarioKey = f.ScenarioKey AND sc.ScenarioType = N'Forecast'
CROSS JOIN (SELECT SUM(ClosingARR) Closing FROM demo.RecurringRevenue WHERE DateKey = 20260930 AND ScenarioKey = 1) a;

-- 4. Subscription revenue = average of opening and closing ARR / 12 (EUR 0.01 rounding per cell)
;WITH rev AS (
    SELECT DateKey, ScenarioKey, SUM(Amount) Sub FROM demo.Financials WHERE AccountKey = 1 GROUP BY DateKey, ScenarioKey),
arr AS (
    SELECT DateKey, ScenarioKey, SUM((OpeningARR + ClosingARR) / 2.0 / 12.0) Implied FROM demo.RecurringRevenue GROUP BY DateKey, ScenarioKey)
INSERT @r SELECT N'Subscription revenue = average ARR / 12', COUNT(*), N'month x scenario deviating by more than EUR 0.50 x 36 cells'
FROM rev JOIN arr ON arr.DateKey = rev.DateKey AND arr.ScenarioKey = rev.ScenarioKey WHERE ABS(rev.Sub - arr.Implied) > 18.0;

-- 5. P&L identities (revenue - COGS = gross profit; gross profit - opex = EBITDA) against the cash table
;WITH pl AS (
    SELECT f.DateKey, f.ScenarioKey,
           SUM(CASE WHEN a.IsRevenue = 1 THEN f.Amount ELSE 0 END) Revenue,
           SUM(CASE WHEN a.AccountGroup = N'Cost of Goods Sold' THEN f.Amount ELSE 0 END) Cogs,
           SUM(CASE WHEN a.AccountGroup IN (N'Sales & Marketing', N'Research & Development', N'General & Administrative') THEN f.Amount ELSE 0 END) Opex
    FROM demo.Financials f JOIN demo.Account a ON a.AccountKey = f.AccountKey GROUP BY f.DateKey, f.ScenarioKey)
INSERT @r SELECT N'EBITDA = Revenue - COGS - Opex equals cash-flow EBITDA', COUNT(*), N'month x scenario mismatches'
FROM pl JOIN demo.CashFlow c ON c.DateKey = pl.DateKey AND c.ScenarioKey = pl.ScenarioKey
WHERE c.EBITDA <> pl.Revenue - pl.Cogs - pl.Opex;

-- 6. Cash roll-forward
INSERT @r SELECT N'Operating cash flow = EBITDA + taxes + interest + working capital', COUNT(*), N'' FROM demo.CashFlow
WHERE OperatingCashFlow <> EBITDA + CashTaxes + InterestIncome + ChangeInWorkingCapital;
INSERT @r SELECT N'Free cash flow = operating cash flow - capex', COUNT(*), N'' FROM demo.CashFlow WHERE FreeCashFlow <> OperatingCashFlow - CapitalExpenditure;
INSERT @r SELECT N'Closing cash = opening cash + free cash flow', COUNT(*), N'' FROM demo.CashFlow WHERE ClosingCash <> OpeningCash + FreeCashFlow;
;WITH c AS (SELECT *, LAG(ClosingCash) OVER (PARTITION BY ScenarioKey ORDER BY DateKey) PrevClosing FROM demo.CashFlow)
INSERT @r SELECT N'Opening cash = prior closing cash', COUNT(*), N'' FROM c WHERE PrevClosing IS NOT NULL AND OpeningCash <> PrevClosing;

-- 7. Scenario coverage
INSERT @r SELECT N'Actuals: 24 month-ends Oct-2024..Sep-2026', CASE WHEN COUNT(DISTINCT DateKey) = 24 AND MIN(DateKey) = 20241031 AND MAX(DateKey) = 20260930 THEN 0 ELSE 1 END, N''
FROM demo.Financials WHERE ScenarioKey = 1;
INSERT @r SELECT N'Budget: 24 month-ends Oct-2024..Sep-2026', CASE WHEN COUNT(DISTINCT DateKey) = 24 AND MIN(DateKey) = 20241031 AND MAX(DateKey) = 20260930 THEN 0 ELSE 1 END, N''
FROM demo.Financials WHERE ScenarioKey = 2;
INSERT @r SELECT N'Forecast ' + sc.Scenario + N': 12 month-ends Oct-2026..Sep-2027', CASE WHEN COUNT(DISTINCT f.DateKey) = 12 AND MIN(f.DateKey) = 20261031 AND MAX(f.DateKey) = 20270930 THEN 0 ELSE 1 END, N''
FROM demo.Financials f JOIN demo.Scenario sc ON sc.ScenarioKey = f.ScenarioKey WHERE sc.ScenarioType = N'Forecast' GROUP BY sc.Scenario;

-- 8. Referential and key sanity
INSERT @r SELECT N'All fact dates are month-ends', COUNT(*), N'' FROM demo.Financials f JOIN demo.[Date] d ON d.DateKey = f.DateKey WHERE d.IsMonthEnd = 0;
INSERT @r SELECT N'Existing dbo.FinancialActuals untouched (3 rows, 275000.00 total)', CASE WHEN COUNT(*) = 3 AND SUM(Amount) = 275000.00 THEN 0 ELSE 1 END, N'' FROM dbo.FinancialActuals;

SELECT CheckName, Failures, CASE WHEN Failures = 0 THEN 'PASS' ELSE 'FAIL' END AS Result, Detail FROM @r ORDER BY CASE WHEN Failures = 0 THEN 1 ELSE 0 END, CheckName;

/* ---- row counts for the record ---- */
SELECT N'Date' AS TableName, COUNT(*) AS Rows FROM demo.[Date]
UNION ALL SELECT N'Financials', COUNT(*) FROM demo.Financials
UNION ALL SELECT N'RecurringRevenue', COUNT(*) FROM demo.RecurringRevenue
UNION ALL SELECT N'Headcount', COUNT(*) FROM demo.Headcount
UNION ALL SELECT N'CashFlow', COUNT(*) FROM demo.CashFlow;
GO
