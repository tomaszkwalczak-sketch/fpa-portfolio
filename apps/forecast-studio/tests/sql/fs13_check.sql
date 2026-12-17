-- FS-13: the baseline job's latest run in [plan].ModelRun. Read-only. Run it with sqlcmd or SSMS against FinanceHub; every row must say PASS.
-- Usage (PowerShell):  sqlcmd -S <server> -d FinanceHub -G -i apps\forecast-studio\tests\sql\fs13_check.sql   (Entra sign-in; -E locally)
SET NOCOUNT ON;

DECLARE @batch UNIQUEIDENTIFIER = (SELECT TOP 1 RunBatchId FROM [plan].ModelRun WHERE RunBatchId IS NOT NULL ORDER BY RunAtUtc DESC, RunId DESC);
DECLARE @asof DATE = (SELECT ActualsThrough FROM demo.SyntheticDataNotice);

;WITH r AS (SELECT * FROM [plan].ModelRun WHERE RunBatchId = @batch),
sel AS (SELECT SeriesKey, SUM(CAST(IsSelected AS INT)) AS n FROM r GROUP BY SeriesKey),
best AS (  -- the selected method must be the one with the lowest WAPE of its series
    SELECT s.SeriesKey FROM r s WHERE s.IsSelected = 1
      AND s.WAPE <= (SELECT MIN(x.WAPE) FROM r x WHERE x.SeriesKey = s.SeriesKey)),
fc AS (    -- 12 forecast months with lo80 <= forecast <= hi80, 6 backtest months
    SELECT r.RunId,
           (SELECT COUNT(*) FROM OPENJSON(r.ForecastJson, '$.forecast')) AS nf,
           (SELECT COUNT(*) FROM OPENJSON(r.ForecastJson, '$.months'))   AS nm,
           (SELECT COUNT(*) FROM OPENJSON(r.BacktestJson, '$.forecast')) AS nb,
           (SELECT COUNT(*) FROM OPENJSON(r.BacktestJson, '$.actual'))   AS na,
           (SELECT COUNT(*) FROM OPENJSON(r.ForecastJson, '$.forecast') f
              JOIN OPENJSON(r.ForecastJson, '$.lo80') l ON l.[key] = f.[key]
              JOIN OPENJSON(r.ForecastJson, '$.hi80') h ON h.[key] = f.[key]
              WHERE CAST(l.value AS FLOAT) > CAST(f.value AS FLOAT) OR CAST(h.value AS FLOAT) < CAST(f.value AS FLOAT)) AS bad_band
    FROM r)
SELECT check_name, expected, actual, CASE WHEN expected = actual THEN 'PASS' ELSE 'FAIL' END AS result FROM (
    SELECT 1 AS n, 'a run exists' AS check_name, 1 AS expected, CASE WHEN @batch IS NULL THEN 0 ELSE 1 END AS actual
    UNION ALL SELECT 2, 'run is for the as-of month of the database (rows with another as-of)', 0, (SELECT COUNT(*) FROM r WHERE AsOfDate <> @asof)
    UNION ALL SELECT 3, 'series in the run', 14, (SELECT COUNT(DISTINCT SeriesKey) FROM r)
    UNION ALL SELECT 4, 'rows in the run (14 series x 5 methods)', 70, (SELECT COUNT(*) FROM r)
    UNION ALL SELECT 5, 'methods per series that do not have exactly 5 distinct methods', 0,
        (SELECT COUNT(*) FROM (SELECT SeriesKey FROM r GROUP BY SeriesKey HAVING COUNT(DISTINCT Method) <> 5) x)
    UNION ALL SELECT 6, 'the 5 method names are AutoETS, Ensemble, Theta, AutoARIMA, SeasonalNaive', 5,
        (SELECT COUNT(DISTINCT Method) FROM r WHERE Method IN (N'AutoETS', N'Ensemble', N'Theta', N'AutoARIMA', N'SeasonalNaive'))
    UNION ALL SELECT 7, 'series without exactly one selected method', 0, (SELECT COUNT(*) FROM sel WHERE n <> 1)
    UNION ALL SELECT 8, 'selected method is the one with the lowest WAPE (series where it is not)', 0,
        (SELECT COUNT(DISTINCT SeriesKey) FROM r) - (SELECT COUNT(*) FROM best)
    UNION ALL SELECT 9, 'rows with a missing WAPE, MASE or bias', 0, (SELECT COUNT(*) FROM r WHERE WAPE IS NULL OR MASE IS NULL OR Bias IS NULL)
    UNION ALL SELECT 10, 'rows without exactly 12 forecast months, 12 month labels, 6 backtest and 6 actual months', 0,
        (SELECT COUNT(*) FROM fc WHERE nf <> 12 OR nm <> 12 OR nb <> 6 OR na <> 6)
    UNION ALL SELECT 11, 'forecast months where the 80% band does not contain the forecast', 0, (SELECT ISNULL(SUM(bad_band), 0) FROM fc)
    UNION ALL SELECT 12, 'fallback rows without a fallback method and a reason', 0,
        (SELECT COUNT(*) FROM r WHERE FallbackUsed = 1 AND (FallbackMethod IS NULL OR FallbackReason IS NULL))
    UNION ALL SELECT 13, 'rows with a fallback method but no fallback flag', 0, (SELECT COUNT(*) FROM r WHERE FallbackUsed = 0 AND FallbackMethod IS NOT NULL)
    UNION ALL SELECT 14, 'rows with fewer than 18 months of history', 0, (SELECT COUNT(*) FROM r WHERE HistoryMonths IS NULL OR HistoryMonths < 18)
    UNION ALL SELECT 15, 'distinct input hashes and run times in the batch (must be 1 and 1)', 2,
        (SELECT COUNT(DISTINCT InputHash) + COUNT(DISTINCT RunAtUtc) FROM r)
) c ORDER BY n;

-- Information (not pass/fail): how each method fitted. The owner's report quotes these numbers.
SELECT Method,
       COUNT(*)                                          AS series,
       SUM(CAST(ISNULL(SeasonalUsed, 0) AS INT))         AS fitted_a_yearly_seasonal_model,
       SUM(CAST(FallbackUsed AS INT))                    AS fell_back,
       SUM(CAST(IsSelected AS INT))                      AS selected_for_series,
       CAST(AVG(WAPE) AS DECIMAL(9,2))                   AS avg_wape_pct,
       CAST(AVG(MASE) AS DECIMAL(9,3))                   AS avg_mase
FROM [plan].ModelRun WHERE RunBatchId = @batch GROUP BY Method ORDER BY Method;

SELECT MIN(FallbackMethod) AS fallback_method, FallbackReason AS why, COUNT(*) AS rows_affected
FROM [plan].ModelRun WHERE RunBatchId = @batch AND FallbackUsed = 1 GROUP BY FallbackReason ORDER BY COUNT(*) DESC;
