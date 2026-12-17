-- V013: fiscal-year attributes in rpt.Date (milestone 2.2). Additive only: the 14 existing columns keep their names, types and meaning;
-- seven columns are added at the end.
--   Fiscal year = October to September, named after the year it ends in (Oct-26 to Sep-27 is FY27).
--   FiscalYear              'FY27'
--   FiscalYearSort          2027 (sorts FiscalYear)
--   FiscalYearStart         first day of the fiscal year (2026-10-01 for FY27)
--   FiscalQuarter           'Q1'..'Q4'  (Q1 = Oct-Dec; fiscal quarters hold the same months as the calendar quarters)
--   FiscalYearQuarter       'FY27 Q1'
--   FiscalYearQuarterSort   20271 (sorts FiscalYearQuarter)
--   FiscalMonthNumber       1 (October) to 12 (September)
-- The legacy columns Year, Quarter, YearQuarter and YearQuarterSort stay and still mean the calendar year and quarter.
ALTER VIEW [rpt].[Date] AS
SELECT d.DateKey, d.[Date], d.[Year], d.Quarter, d.YearQuarter, d.YearQuarterSort, d.MonthNumber, d.MonthName, d.MonthShort,
       d.YearMonth, d.YearMonthSort, d.DayOfMonth, d.IsMonthEnd, d.PeriodType,
       CAST(N'FY' + RIGHT(CAST(f.FiscalYearNumber AS NVARCHAR(4)), 2) AS NVARCHAR(4))                                   AS FiscalYear,
       CAST(f.FiscalYearNumber AS INT)                                                                                  AS FiscalYearSort,
       CAST(DATEFROMPARTS(f.FiscalYearNumber - 1, 10, 1) AS DATE)                                                       AS FiscalYearStart,
       CAST(N'Q' + CAST((f.FiscalMonthNumber - 1) / 3 + 1 AS NVARCHAR(1)) AS NVARCHAR(2))                               AS FiscalQuarter,
       CAST(N'FY' + RIGHT(CAST(f.FiscalYearNumber AS NVARCHAR(4)), 2) + N' Q' + CAST((f.FiscalMonthNumber - 1) / 3 + 1 AS NVARCHAR(1)) AS NVARCHAR(7)) AS FiscalYearQuarter,
       CAST(f.FiscalYearNumber * 10 + (f.FiscalMonthNumber - 1) / 3 + 1 AS INT)                                         AS FiscalYearQuarterSort,
       CAST(f.FiscalMonthNumber AS TINYINT)                                                                             AS FiscalMonthNumber
FROM [demo].[Date] d
CROSS APPLY (SELECT YEAR(d.[Date]) + CASE WHEN MONTH(d.[Date]) >= 10 THEN 1 ELSE 0 END AS FiscalYearNumber,
                    (MONTH(d.[Date]) + 2) % 12 + 1                                      AS FiscalMonthNumber) f;
GO
