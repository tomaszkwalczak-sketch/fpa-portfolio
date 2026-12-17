-- V006: the rpt read model (docs/DATA_CONTRACT.md section 3) and the allocation mix used by publishing.
-- Views 1-12 keep exactly the column names and types of the demo tables, so Power BI only changes the schema name.
-- Published versions enter as extra rows (ScenarioType = 'Version', never 'Forecast'), see contract section 3.2.

CREATE VIEW [rpt].[Date] AS
SELECT DateKey, [Date], [Year], Quarter, YearQuarter, YearQuarterSort, MonthNumber, MonthName, MonthShort,
       YearMonth, YearMonthSort, DayOfMonth, IsMonthEnd, PeriodType
FROM [demo].[Date];
GO

CREATE VIEW [rpt].[Scenario] AS
SELECT ScenarioKey, Scenario, ScenarioType, ScenarioCase, SortOrder,
       CAST(NULL AS NVARCHAR(30))  AS VersionName,
       CAST(NULL AS NVARCHAR(10))  AS ForecastCase,
       CAST(NULL AS DATE)          AS AsOfDate,
       CAST(NULL AS DATETIME2(0))  AS PublishedAtUtc,
       CAST(NULL AS NVARCHAR(40))  AS PublishedBy,
       CAST(NULL AS BIT)           AS IsOfficial,
       CAST(NULL AS NVARCHAR(200)) AS VersionComment
FROM [demo].[Scenario]
UNION ALL
SELECT v.ScenarioKey, v.VersionName, N'Version', N'Version', v.ScenarioKey,
       v.VersionName, v.ForecastCase, v.AsOfDate, v.PublishedAtUtc, v.PublishedBy, v.IsOfficial, v.Comment
FROM [plan].[ForecastVersion] v
WHERE v.[Status] = N'Published';
GO

CREATE VIEW [rpt].[Department] AS
SELECT DepartmentKey, Department, CostFunction, SortOrder FROM [demo].[Department];
GO
CREATE VIEW [rpt].[Account] AS
SELECT AccountKey, AccountCode, Account, AccountGroup, AccountGroupSort, CostType, DepartmentKey, IsRevenue FROM [demo].[Account];
GO
CREATE VIEW [rpt].[Region] AS
SELECT RegionKey, Region, SortOrder FROM [demo].[Region];
GO
CREATE VIEW [rpt].[Product] AS
SELECT ProductKey, Product, ProductFamily, SortOrder FROM [demo].[Product];
GO
CREATE VIEW [rpt].[CustomerSegment] AS
SELECT SegmentKey, CustomerSegment, SortOrder FROM [demo].[CustomerSegment];
GO
CREATE VIEW [rpt].[ProfitAndLossLine] AS
SELECT LineKey, LineCode, ProfitAndLossLine, LineType, SortOrder, IndentLevel, IsSubtotal FROM [demo].[ProfitAndLossLine];
GO

CREATE VIEW [rpt].[Financials] AS
SELECT DateKey, ScenarioKey, AccountKey, DepartmentKey, RegionKey, ProductKey, SegmentKey, Amount
FROM [demo].[Financials]
UNION ALL
SELECT p.DateKey, v.ScenarioKey, p.AccountKey, p.DepartmentKey, p.RegionKey, p.ProductKey, p.SegmentKey, p.Amount
FROM [plan].[PublishedFinancials] p
JOIN [plan].[ForecastVersion] v ON v.VersionId = p.VersionId AND v.[Status] = N'Published';
GO

CREATE VIEW [rpt].[RecurringRevenue] AS
SELECT DateKey, ScenarioKey, RegionKey, ProductKey, SegmentKey, OpeningARR, NewBusinessARR, ExpansionARR, ContractionARR,
       ChurnedARR, ClosingARR, OpeningCustomers, NewCustomers, ChurnedCustomers, ClosingCustomers
FROM [demo].[RecurringRevenue]
UNION ALL
SELECT p.DateKey, v.ScenarioKey, p.RegionKey, p.ProductKey, p.SegmentKey, p.OpeningARR, p.NewBusinessARR, p.ExpansionARR,
       p.ContractionARR, p.ChurnedARR, p.ClosingARR, p.OpeningCustomers, p.NewCustomers, p.ChurnedCustomers, p.ClosingCustomers
FROM [plan].[PublishedRecurringRevenue] p
JOIN [plan].[ForecastVersion] v ON v.VersionId = p.VersionId AND v.[Status] = N'Published';
GO

CREATE VIEW [rpt].[Headcount] AS
SELECT DateKey, ScenarioKey, DepartmentKey, Headcount FROM [demo].[Headcount]
UNION ALL
SELECT p.DateKey, v.ScenarioKey, p.DepartmentKey, p.Headcount
FROM [plan].[PublishedHeadcount] p
JOIN [plan].[ForecastVersion] v ON v.VersionId = p.VersionId AND v.[Status] = N'Published';
GO

CREATE VIEW [rpt].[CashFlow] AS
SELECT DateKey, ScenarioKey, OpeningCash, EBITDA, CashTaxes, InterestIncome, ChangeInWorkingCapital, OperatingCashFlow,
       CapitalExpenditure, FreeCashFlow, ClosingCash
FROM [demo].[CashFlow]
UNION ALL
SELECT p.DateKey, v.ScenarioKey, p.OpeningCash, p.EBITDA, p.CashTaxes, p.InterestIncome, p.ChangeInWorkingCapital,
       p.OperatingCashFlow, p.CapitalExpenditure, p.FreeCashFlow, p.ClosingCash
FROM [plan].[PublishedCashFlow] p
JOIN [plan].[ForecastVersion] v ON v.VersionId = p.VersionId AND v.[Status] = N'Published';
GO

-- Official versions only, months that have since become actual: what each method said against what happened.
CREATE VIEW [rpt].[ForecastAccuracy] AS
WITH actual_scenario AS (
    SELECT ScenarioKey FROM [demo].[Scenario] WHERE ScenarioType = N'Actual'
), as_of AS (
    SELECT YEAR(ActualsThrough) * 10000 + MONTH(ActualsThrough) * 100 + DAY(ActualsThrough) AS AsOfKey
    FROM [demo].[SyntheticDataNotice]
), actuals AS (
    SELECT f.DateKey, N'Revenue' AS Metric, CAST(SUM(f.Amount) AS DECIMAL(18,2)) AS ActualValue
    FROM [demo].[Financials] f
    JOIN [demo].[Account] a ON a.AccountKey = f.AccountKey AND a.IsRevenue = 1
    JOIN actual_scenario s ON s.ScenarioKey = f.ScenarioKey
    GROUP BY f.DateKey
    UNION ALL
    SELECT c.DateKey, N'EBITDA', c.EBITDA
    FROM [demo].[CashFlow] c JOIN actual_scenario s ON s.ScenarioKey = c.ScenarioKey
    UNION ALL
    SELECT r.DateKey, N'ARR', CAST(SUM(r.ClosingARR) AS DECIMAL(18,2))
    FROM [demo].[RecurringRevenue] r JOIN actual_scenario s ON s.ScenarioKey = r.ScenarioKey
    GROUP BY r.DateKey
)
SELECT v.ScenarioKey,
       st.DateKey,
       st.Metric,
       MAX(CASE WHEN st.Step = N'Naive'       THEN st.Value END) AS NaiveValue,
       MAX(CASE WHEN st.Step = N'Statistical' THEN st.Value END) AS StatisticalValue,
       MAX(CASE WHEN st.Step = N'DriversOnly' THEN st.Value END) AS DriversOnlyValue,
       MAX(CASE WHEN st.Step = N'Final'       THEN st.Value END) AS ForecastValue,
       a.ActualValue
FROM [plan].[PublishedStepValue] st
JOIN [plan].[ForecastVersion] v ON v.VersionId = st.VersionId AND v.[Status] = N'Published' AND v.IsOfficial = 1
JOIN as_of ON st.DateKey <= as_of.AsOfKey
JOIN actuals a ON a.DateKey = st.DateKey AND a.Metric = st.Metric
GROUP BY v.ScenarioKey, st.DateKey, st.Metric, a.ActualValue;
GO

/* ------------------------------- accounts payable (invoice app) ------------------------------- */
CREATE VIEW [rpt].[ApVendor] AS
SELECT v.VendorId AS VendorKey, v.VendorName, v.Country, v.Currency, a.AccountKey AS DefaultAccountKey, v.IsSeed
FROM [ap].[Vendor] v
LEFT JOIN [demo].[Account] a ON a.AccountCode = v.DefaultAccountCode;
GO

-- Draft invoices are not part of the read model.
CREATE VIEW [rpt].[ApInvoice] AS
SELECT i.InvoiceId AS InvoiceKey, i.InvoiceNumber, i.VendorId AS VendorKey, i.InvoiceDate, i.PostingDateKey, i.DueDate,
       i.Currency, i.NetAmountLcy, i.TaxAmountLcy, i.GrossAmountLcy, i.FxRate, i.GrossAmount, i.[Status], i.[Source],
       i.ExtractionConfidence, i.ProcessingSeconds, i.AiCostUsd, i.CreatedAtUtc, i.PostedAtUtc
FROM [ap].[Invoice] i
WHERE i.[Status] <> N'Draft';
GO

CREATE VIEW [rpt].[ApInvoiceLine] AS
SELECT l.InvoiceId AS InvoiceKey, l.LineNumber, l.[Description], l.Quantity, l.UnitPriceLcy, l.NetAmount, l.TaxRate,
       l.AccountKey, l.DepartmentKey, l.RegionKey, l.CodingConfidence, l.CodingReason, l.CodingChangedByUser
FROM [ap].[InvoiceLine] l
JOIN [ap].[Invoice] i ON i.InvoiceId = l.InvoiceId AND i.[Status] <> N'Draft';
GO

CREATE VIEW [rpt].[LedgerAccount] AS
SELECT AccountCode AS LedgerAccountCode, CAST(Account AS NVARCHAR(60)) AS LedgerAccountName,
       CAST(N'P&L' AS NVARCHAR(14)) AS AccountClass, AccountKey
FROM [demo].[Account]
UNION ALL
SELECT LedgerAccountCode, LedgerAccountName, N'Balance sheet', CAST(NULL AS INT)
FROM [ap].[BalanceSheetAccount];
GO

CREATE VIEW [rpt].[ApJournalLine] AS
SELECT e.JournalEntryId AS JournalEntryKey, e.InvoiceId AS InvoiceKey, e.PostingDateKey, e.EntryType, l.LineNumber,
       l.LedgerAccountCode, a.LedgerAccountName, l.AccountKey, l.DepartmentKey, l.RegionKey, l.Debit, l.Credit, e.PostedAtUtc
FROM [ap].[JournalLine] l
JOIN [ap].[JournalEntry] e ON e.JournalEntryId = l.JournalEntryId
JOIN [rpt].[LedgerAccount] a ON a.LedgerAccountCode = l.LedgerAccountCode;
GO

-- Read by the Platform API (Excel workbook): posted, not reversed, not yet matched.
CREATE VIEW [rpt].[OpenInvoices] AS
SELECT i.InvoiceId AS InvoiceKey, i.InvoiceNumber, i.VendorId AS VendorKey, v.VendorName, i.InvoiceDate, i.DueDate,
       i.Currency, i.GrossAmountLcy, i.GrossAmount, i.PostingDateKey, i.PostedAtUtc
FROM [ap].[Invoice] i
JOIN [ap].[Vendor] v ON v.VendorId = i.VendorId
WHERE i.[Status] = N'Posted' AND i.MatchedAtUtc IS NULL;
GO

/* ------------------- allocation mix: how a forecast is spread to the full grain ------------------- */
-- PnL rows: share of each account's actual amount over the 12 months up to @AsOfDate, per region x product x segment.
-- Arr rows: share of each segment in the closing ARR of its region x product at @AsOfDate.
CREATE FUNCTION [plan].[fn_AllocationMix] (@AsOfDate DATE)
RETURNS TABLE
AS
RETURN
(
    WITH keys AS (
        SELECT YEAR(@AsOfDate) * 10000 + MONTH(@AsOfDate) * 100 + DAY(@AsOfDate) AS AsOfKey,
               YEAR(EOMONTH(@AsOfDate, -12)) * 10000 + MONTH(EOMONTH(@AsOfDate, -12)) * 100 + DAY(EOMONTH(@AsOfDate, -12)) AS FromKey
    ), actual_scenario AS (
        SELECT ScenarioKey FROM [demo].[Scenario] WHERE ScenarioType = N'Actual'
    ), pnl AS (
        SELECT f.AccountKey, f.RegionKey, f.ProductKey, f.SegmentKey, CAST(SUM(f.Amount) AS FLOAT) AS Amount
        FROM [demo].[Financials] f
        JOIN actual_scenario s ON s.ScenarioKey = f.ScenarioKey
        CROSS JOIN keys k
        WHERE f.DateKey > k.FromKey AND f.DateKey <= k.AsOfKey
        GROUP BY f.AccountKey, f.RegionKey, f.ProductKey, f.SegmentKey
    ), arr AS (
        SELECT r.RegionKey, r.ProductKey, r.SegmentKey, CAST(SUM(r.ClosingARR) AS FLOAT) AS Closing
        FROM [demo].[RecurringRevenue] r
        JOIN actual_scenario s ON s.ScenarioKey = r.ScenarioKey
        CROSS JOIN keys k
        WHERE r.DateKey = k.AsOfKey
        GROUP BY r.RegionKey, r.ProductKey, r.SegmentKey
    )
    SELECT CAST(N'PnL' AS NVARCHAR(3)) AS MixType, AccountKey, RegionKey, ProductKey, SegmentKey,
           CAST(Amount / NULLIF(SUM(Amount) OVER (PARTITION BY AccountKey), 0) AS DECIMAL(19,10)) AS Share
    FROM pnl
    WHERE Amount > 0
    UNION ALL
    SELECT N'Arr', CAST(NULL AS INT), RegionKey, ProductKey, SegmentKey,
           CAST(Closing / NULLIF(SUM(Closing) OVER (PARTITION BY RegionKey, ProductKey), 0) AS DECIMAL(19,10))
    FROM arr
    WHERE Closing > 0
);
GO

CREATE VIEW [plan].[vw_AllocationMix] AS
SELECT m.MixType, m.AccountKey, m.RegionKey, m.ProductKey, m.SegmentKey, m.Share
FROM [demo].[SyntheticDataNotice] n
CROSS APPLY [plan].[fn_AllocationMix](n.ActualsThrough) m;
GO
