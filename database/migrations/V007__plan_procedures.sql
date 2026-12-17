-- V007: plan procedures (docs/DATA_CONTRACT.md section 3.3).
--   plan.usp_AllocateLargestRemainder  internal helper: splits cents so the parts add up exactly
--   plan.usp_RemovePublishedRows       internal helper: removes a version's published rows
--   plan.usp_PublishVersion            validates a payload, allocates it to the full grain, publishes
--   plan.usp_ArchiveVersion            removes a visitor version from rpt
-- The procedures write the Published* tables; app roles have no table rights and run them through ownership chaining.
-- Every name is bracketed: [plan] is a reserved word.

/* ------------------------------------------------------------------------------------------------
   Largest-remainder allocation. The caller creates #lrm_in (GroupId, CellRef, Weight, TotalCents) and #lrm_out
   (GroupId, CellRef, Cents). For every group the parts add up to TotalCents exactly.
   ------------------------------------------------------------------------------------------------ */
CREATE PROCEDURE [plan].[usp_AllocateLargestRemainder]
AS
BEGIN
    SET NOCOUNT ON;
    WITH weighted AS (
        SELECT GroupId, CellRef, TotalCents,
               CAST(Weight AS FLOAT) / NULLIF(SUM(CAST(Weight AS FLOAT)) OVER (PARTITION BY GroupId), 0) AS W
        FROM #lrm_in
    ), shares AS (
        SELECT GroupId, CellRef, TotalCents, CAST(TotalCents AS FLOAT) * W AS Raw FROM weighted
    ), floored AS (
        SELECT GroupId, CellRef, TotalCents, CAST(FLOOR(Raw) AS BIGINT) AS FloorCents, Raw - FLOOR(Raw) AS Frac FROM shares
    ), ranked AS (
        SELECT GroupId, CellRef, FloorCents,
               TotalCents - SUM(FloorCents) OVER (PARTITION BY GroupId) AS Leftover,
               ROW_NUMBER() OVER (PARTITION BY GroupId ORDER BY Frac DESC, CellRef) AS Rn
        FROM floored
    )
    INSERT INTO #lrm_out (GroupId, CellRef, Cents)
    SELECT GroupId, CellRef, FloorCents + CASE WHEN Rn <= Leftover THEN 1 ELSE 0 END FROM ranked;
END
GO

CREATE PROCEDURE [plan].[usp_RemovePublishedRows] @VersionId INT
AS
BEGIN
    SET NOCOUNT ON;
    DELETE FROM [plan].[PublishedFinancials]        WHERE VersionId = @VersionId;
    DELETE FROM [plan].[PublishedRecurringRevenue]  WHERE VersionId = @VersionId;
    DELETE FROM [plan].[PublishedHeadcount]         WHERE VersionId = @VersionId;
    DELETE FROM [plan].[PublishedCashFlow]          WHERE VersionId = @VersionId;
    DELETE FROM [plan].[PublishedStepValue]         WHERE VersionId = @VersionId;
END
GO

/* ------------------------------------------------------------------------------------------------
   Publish. In one transaction: (1) check the version and its owner, (2) check the publish limits,
   (3) validate the payload, (4) allocate to the full grain, (5) write the published tables, (6) set the status,
   (7) archive the oldest visitor versions above the cap. Returns the check totals, which must equal the payload's.
   Errors 50001-50030. Any error rolls everything back.
   ------------------------------------------------------------------------------------------------ */
CREATE PROCEDURE [plan].[usp_PublishVersion]
    @VersionId    INT,
    @SessionId    UNIQUEIDENTIFIER,
    @PayloadJson  NVARCHAR(MAX),
    @PublishedBy  NVARCHAR(40)
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @Privileged BIT = CASE WHEN IS_MEMBER(N'db_owner') = 1 OR IS_MEMBER(N'role_jobs') = 1 THEN 1 ELSE 0 END;
    DECLARE @Status NVARCHAR(10), @IsOfficial BIT, @Owner UNIQUEIDENTIFIER, @AsOf DATE;
    DECLARE @Message NVARCHAR(400), @Count INT, @Number INT;

    BEGIN TRY
        BEGIN TRANSACTION;

        /* (1) the version, its status and its owner */
        SELECT @Status = [Status], @IsOfficial = IsOfficial, @Owner = SessionId, @AsOf = AsOfDate
        FROM [plan].[ForecastVersion] WITH (UPDLOCK, HOLDLOCK)
        WHERE VersionId = @VersionId;
        IF @Status IS NULL THROW 50001, N'Version not found.', 1;
        IF @Status IN (N'Published', N'Archived') THROW 50002, N'The version is already published.', 1;
        IF @IsOfficial = 1
        BEGIN
            IF @Privileged = 0 THROW 50003, N'Official versions can only be published by jobs.', 1;
        END
        ELSE IF @SessionId IS NULL OR @Owner IS NULL OR @Owner <> @SessionId
            THROW 50003, N'The version belongs to another session.', 1;

        /* (2) publish limits (official versions are not limited) */
        IF @IsOfficial = 0
        BEGIN
            DECLARE @MaxPerDay INT = COALESCE(TRY_CAST((SELECT SettingValue FROM [plan].[Setting]
                                                        WHERE SettingKey = N'Publish.MaxPerSessionPerDay') AS INT), 3);
            IF (SELECT COUNT(*) FROM [plan].[ForecastVersion]
                WHERE SessionId = @SessionId AND PublishedAtUtc >= CAST(CAST(SYSUTCDATETIME() AS DATE) AS DATETIME2(0))) >= @MaxPerDay
                THROW 50004, N'Publish limit reached: too many versions published by this session today.', 1;
        END

        /* (3) validate the payload */
        IF @PayloadJson IS NULL OR ISJSON(@PayloadJson) <> 1 THROW 50010, N'The payload is not valid JSON.', 1;
        IF TRY_CAST(JSON_VALUE(@PayloadJson, N'$.versionId') AS INT) IS NULL
           OR TRY_CAST(JSON_VALUE(@PayloadJson, N'$.versionId') AS INT) <> @VersionId
            THROW 50010, N'The payload versionId does not match the version being published.', 1;
        IF TRY_CAST(JSON_VALUE(@PayloadJson, N'$.asOf') AS DATE) IS NULL OR TRY_CAST(JSON_VALUE(@PayloadJson, N'$.asOf') AS DATE) <> @AsOf
            THROW 50010, N'The payload asOf does not match the as-of date of the version.', 1;

        -- the 12 months: the month-ends right after the version's as-of month
        CREATE TABLE #months (Idx INT NOT NULL PRIMARY KEY, MonthEnd DATE NOT NULL, DateKey INT NOT NULL);
        INSERT INTO #months (Idx, MonthEnd, DateKey)
        SELECT CAST(m.[key] AS INT), TRY_CAST(m.[value] AS DATE), 0 FROM OPENJSON(@PayloadJson, N'$.months') m
        WHERE TRY_CAST(m.[value] AS DATE) IS NOT NULL;
        IF (SELECT COUNT(*) FROM #months) <> 12 OR (SELECT MIN(Idx) FROM #months) <> 0 OR (SELECT MAX(Idx) FROM #months) <> 11
            THROW 50011, N'The payload must contain exactly 12 valid months.', 1;
        IF EXISTS (SELECT 1 FROM #months WHERE MonthEnd <> EOMONTH(@AsOf, Idx + 1))
            THROW 50011, N'The 12 months must be the month-ends directly after the as-of month.', 1;
        UPDATE #months SET DateKey = YEAR(MonthEnd) * 10000 + MONTH(MonthEnd) * 100 + DAY(MonthEnd);
        IF EXISTS (SELECT 1 FROM #months m LEFT JOIN [demo].[Date] d ON d.DateKey = m.DateKey WHERE d.DateKey IS NULL)
            THROW 50011, N'A payload month is outside the Date table.', 1;

        -- P&L rows (engine grain): account, optional region and product, 12 amounts
        CREATE TABLE #pnl_row (RowId INT NOT NULL PRIMARY KEY, AccountKey INT NULL, RegionKey INT NULL, ProductKey INT NULL);
        INSERT INTO #pnl_row (RowId, AccountKey, RegionKey, ProductKey)
        SELECT CAST(r.[key] AS INT), a.AccountKey, rg.RegionKey, pr.ProductKey
        FROM OPENJSON(@PayloadJson, N'$.pnl') r
        LEFT JOIN [demo].[Account] a ON a.AccountCode = JSON_VALUE(r.[value], N'$.accountCode')
        LEFT JOIN [demo].[Region] rg ON rg.Region = JSON_VALUE(r.[value], N'$.region')
        LEFT JOIN [demo].[Product] pr ON pr.Product = JSON_VALUE(r.[value], N'$.product');
        IF NOT EXISTS (SELECT 1 FROM #pnl_row) THROW 50012, N'The payload has no P&L rows.', 1;
        IF EXISTS (SELECT 1 FROM #pnl_row WHERE AccountKey IS NULL) THROW 50012, N'A P&L row has an unknown account code.', 1;
        IF EXISTS (SELECT 1 FROM OPENJSON(@PayloadJson, N'$.pnl') r JOIN #pnl_row p ON p.RowId = CAST(r.[key] AS INT)
                   WHERE (p.RegionKey IS NULL AND JSON_VALUE(r.[value], N'$.region') IS NOT NULL)
                      OR (p.ProductKey IS NULL AND JSON_VALUE(r.[value], N'$.product') IS NOT NULL))
            THROW 50012, N'A P&L row has an unknown region or product.', 1;
        CREATE TABLE #pnl (RowId INT NOT NULL, Idx INT NOT NULL, Cents BIGINT NOT NULL, PRIMARY KEY (RowId, Idx));
        INSERT INTO #pnl (RowId, Idx, Cents)
        SELECT CAST(r.[key] AS INT), CAST(a.[key] AS INT),
               CAST(ROUND(CAST(CAST(a.[value] AS FLOAT) AS DECIMAL(28,6)) * 100, 0) AS BIGINT)
        FROM OPENJSON(@PayloadJson, N'$.pnl') r CROSS APPLY OPENJSON(r.[value], N'$.amounts') a
        WHERE TRY_CAST(a.[value] AS FLOAT) IS NOT NULL AND CAST(a.[key] AS INT) BETWEEN 0 AND 11;
        IF EXISTS (SELECT 1 FROM #pnl_row r LEFT JOIN #pnl p ON p.RowId = r.RowId GROUP BY r.RowId HAVING COUNT(p.Idx) <> 12)
            THROW 50012, N'Every P&L row needs exactly 12 numeric amounts.', 1;
        IF EXISTS (SELECT 1 FROM #pnl WHERE Cents < 0) THROW 50012, N'P&L amounts must not be negative (revenue and costs are positive).', 1;
        IF EXISTS (SELECT a.AccountKey FROM [demo].[Account] a
                   WHERE NOT EXISTS (SELECT 1 FROM #pnl_row r WHERE r.AccountKey = a.AccountKey))
            THROW 50012, N'The payload must contain all 18 accounts.', 1;

        -- ARR bridge rows: region x product, 6 series of 12 numbers
        CREATE TABLE #arr_row (RowId INT NOT NULL PRIMARY KEY, RegionKey INT NULL, ProductKey INT NULL);
        INSERT INTO #arr_row (RowId, RegionKey, ProductKey)
        SELECT CAST(r.[key] AS INT), rg.RegionKey, pr.ProductKey
        FROM OPENJSON(@PayloadJson, N'$.arr') r
        LEFT JOIN [demo].[Region] rg ON rg.Region = JSON_VALUE(r.[value], N'$.region')
        LEFT JOIN [demo].[Product] pr ON pr.Product = JSON_VALUE(r.[value], N'$.product');
        IF NOT EXISTS (SELECT 1 FROM #arr_row) THROW 50013, N'The payload has no ARR rows.', 1;
        IF EXISTS (SELECT 1 FROM #arr_row WHERE RegionKey IS NULL OR ProductKey IS NULL)
            THROW 50013, N'An ARR row has an unknown region or product.', 1;
        IF EXISTS (SELECT RegionKey, ProductKey FROM #arr_row GROUP BY RegionKey, ProductKey HAVING COUNT(*) > 1)
            THROW 50013, N'Two ARR rows describe the same region and product.', 1;
        CREATE TABLE #arr (RowId INT NOT NULL, Idx INT NOT NULL, Series NVARCHAR(12) NOT NULL, Cents BIGINT NOT NULL,
                           PRIMARY KEY (RowId, Series, Idx));
        INSERT INTO #arr (RowId, Idx, Series, Cents)
        SELECT CAST(r.[key] AS INT), CAST(a.[key] AS INT), s.Series,
               CAST(ROUND(CAST(CAST(a.[value] AS FLOAT) AS DECIMAL(28,6)) * 100, 0) AS BIGINT)
        FROM OPENJSON(@PayloadJson, N'$.arr') r
        CROSS JOIN (VALUES (N'open', N'$.open'), (N'newBusiness', N'$.newBusiness'), (N'expansion', N'$.expansion'),
                           (N'contraction', N'$.contraction'), (N'churn', N'$.churn'), (N'close', N'$.close')) s (Series, Path)
        CROSS APPLY OPENJSON(r.[value], s.Path) a
        WHERE TRY_CAST(a.[value] AS FLOAT) IS NOT NULL AND CAST(a.[key] AS INT) BETWEEN 0 AND 11;
        IF EXISTS (SELECT 1 FROM #arr_row r CROSS JOIN (VALUES (N'open'), (N'newBusiness'), (N'expansion'), (N'contraction'), (N'churn'), (N'close')) s (Series)
                   LEFT JOIN #arr a ON a.RowId = r.RowId AND a.Series = s.Series GROUP BY r.RowId, s.Series HAVING COUNT(a.Idx) <> 12)
            THROW 50013, N'Every ARR series needs exactly 12 numeric values.', 1;
        -- the bridge closes (within 1 cent per month) and each opening equals the previous closing
        IF EXISTS (SELECT 1 FROM #arr o
                   JOIN #arr n ON n.RowId = o.RowId AND n.Idx = o.Idx AND n.Series = N'newBusiness'
                   JOIN #arr e ON e.RowId = o.RowId AND e.Idx = o.Idx AND e.Series = N'expansion'
                   JOIN #arr c ON c.RowId = o.RowId AND c.Idx = o.Idx AND c.Series = N'contraction'
                   JOIN #arr h ON h.RowId = o.RowId AND h.Idx = o.Idx AND h.Series = N'churn'
                   JOIN #arr z ON z.RowId = o.RowId AND z.Idx = o.Idx AND z.Series = N'close'
                   WHERE o.Series = N'open' AND ABS(z.Cents - (o.Cents + n.Cents + e.Cents - c.Cents - h.Cents)) > 1)
            THROW 50013, N'The ARR bridge does not close: close <> open + new + expansion - contraction - churn.', 1;
        IF EXISTS (SELECT 1 FROM #arr o JOIN #arr z ON z.RowId = o.RowId AND z.Idx = o.Idx - 1 AND z.Series = N'close'
                   WHERE o.Series = N'open' AND ABS(o.Cents - z.Cents) > 1)
            THROW 50013, N'The ARR opening of a month does not equal the closing of the previous month.', 1;
        IF EXISTS (SELECT 1 FROM #arr WHERE Cents < 0) THROW 50013, N'ARR values must not be negative.', 1;

        -- headcount: every department that has headcount in the demo data, 12 values
        CREATE TABLE #hc_row (RowId INT NOT NULL PRIMARY KEY, DepartmentKey INT NULL);
        INSERT INTO #hc_row (RowId, DepartmentKey)
        SELECT CAST(r.[key] AS INT), d.DepartmentKey
        FROM OPENJSON(@PayloadJson, N'$.headcount') r
        LEFT JOIN [demo].[Department] d ON d.Department = JSON_VALUE(r.[value], N'$.department');
        IF EXISTS (SELECT 1 FROM #hc_row WHERE DepartmentKey IS NULL) THROW 50014, N'A headcount row has an unknown department.', 1;
        CREATE TABLE #hc (DepartmentKey INT NOT NULL, Idx INT NOT NULL, Headcount INT NOT NULL, PRIMARY KEY (DepartmentKey, Idx));
        INSERT INTO #hc (DepartmentKey, Idx, Headcount)
        SELECT h.DepartmentKey, CAST(a.[key] AS INT), CAST(ROUND(CAST(a.[value] AS FLOAT), 0) AS INT)
        FROM #hc_row h
        JOIN OPENJSON(@PayloadJson, N'$.headcount') r ON CAST(r.[key] AS INT) = h.RowId
        CROSS APPLY OPENJSON(r.[value], N'$.close') a
        WHERE TRY_CAST(a.[value] AS FLOAT) IS NOT NULL AND CAST(a.[key] AS INT) BETWEEN 0 AND 11;
        IF EXISTS (SELECT 1 FROM #hc GROUP BY DepartmentKey HAVING COUNT(*) <> 12)
           OR EXISTS (SELECT DISTINCT DepartmentKey FROM [demo].[Headcount] EXCEPT SELECT DepartmentKey FROM #hc)
           OR EXISTS (SELECT 1 FROM #hc WHERE Headcount < 0)
            THROW 50014, N'Headcount needs 12 non-negative values for every department that has headcount.', 1;

        -- cash flow: nine series of 12 numbers, recomputed so the identities hold to the cent
        CREATE TABLE #cash_in (Idx INT NOT NULL, Series NVARCHAR(20) NOT NULL, Cents BIGINT NOT NULL, PRIMARY KEY (Series, Idx));
        INSERT INTO #cash_in (Idx, Series, Cents)
        SELECT CAST(a.[key] AS INT), s.Series, CAST(ROUND(CAST(CAST(a.[value] AS FLOAT) AS DECIMAL(28,6)) * 100, 0) AS BIGINT)
        FROM (VALUES (N'opening', N'$.cash.opening'), (N'ebitda', N'$.cash.ebitda'), (N'cashTaxes', N'$.cash.cashTaxes'),
                     (N'interest', N'$.cash.interest'), (N'workingCapital', N'$.cash.workingCapital'),
                     (N'operatingCashFlow', N'$.cash.operatingCashFlow'), (N'capex', N'$.cash.capex'),
                     (N'freeCashFlow', N'$.cash.freeCashFlow'), (N'closing', N'$.cash.closing')) s (Series, Path)
        CROSS APPLY OPENJSON(@PayloadJson, s.Path) a
        WHERE TRY_CAST(a.[value] AS FLOAT) IS NOT NULL AND CAST(a.[key] AS INT) BETWEEN 0 AND 11;
        IF (SELECT COUNT(*) FROM #cash_in) <> 108 THROW 50015, N'The cash flow needs nine series of exactly 12 numeric values.', 1;
        CREATE TABLE #cash (Idx INT NOT NULL PRIMARY KEY, Opening BIGINT, Ebitda BIGINT, Taxes BIGINT, Interest BIGINT, Wc BIGINT,
                            Ocf BIGINT, Capex BIGINT, Fcf BIGINT, Closing BIGINT);
        INSERT INTO #cash (Idx, Opening, Ebitda, Taxes, Interest, Wc, Capex)
        SELECT Idx,
               MAX(CASE WHEN Series = N'opening' THEN Cents END), MAX(CASE WHEN Series = N'ebitda' THEN Cents END),
               MAX(CASE WHEN Series = N'cashTaxes' THEN Cents END), MAX(CASE WHEN Series = N'interest' THEN Cents END),
               MAX(CASE WHEN Series = N'workingCapital' THEN Cents END), MAX(CASE WHEN Series = N'capex' THEN Cents END)
        FROM #cash_in GROUP BY Idx;
        UPDATE c SET Ocf = c.Ebitda + c.Taxes + c.Interest + c.Wc, Fcf = c.Ebitda + c.Taxes + c.Interest + c.Wc - c.Capex FROM #cash c;
        UPDATE #cash SET Closing = Opening + Fcf WHERE Idx = 0;
        SET @Number = 1;
        WHILE @Number <= 11
        BEGIN
            UPDATE c SET Opening = p.Closing, Closing = p.Closing + c.Fcf FROM #cash c JOIN #cash p ON p.Idx = c.Idx - 1 WHERE c.Idx = @Number;
            SET @Number += 1;
        END
        -- the payload's own cash totals must agree with the recomputed ones (cash rolls forward)
        IF EXISTS (SELECT 1 FROM #cash c JOIN #cash_in i ON i.Idx = c.Idx AND i.Series = N'closing' WHERE ABS(i.Cents - c.Closing) > 100)
           OR EXISTS (SELECT 1 FROM #cash c JOIN #cash_in i ON i.Idx = c.Idx AND i.Series = N'operatingCashFlow' WHERE ABS(i.Cents - c.Ocf) > 2)
           OR EXISTS (SELECT 1 FROM #cash c JOIN #cash_in i ON i.Idx = c.Idx AND i.Series = N'freeCashFlow' WHERE ABS(i.Cents - c.Fcf) > 2)
            THROW 50015, N'The cash flow does not roll forward: closing <> opening + free cash flow.', 1;

        /* (4) allocate to the full grain with the last-12-month actual mix, largest remainder (exact to the cent) */
        CREATE TABLE #mix (CellRef INT IDENTITY(1,1) NOT NULL PRIMARY KEY, MixType NVARCHAR(3) NOT NULL, AccountKey INT NULL,
                           RegionKey INT NOT NULL, ProductKey INT NOT NULL, SegmentKey INT NOT NULL, Share DECIMAL(19,10) NOT NULL);
        INSERT INTO #mix (MixType, AccountKey, RegionKey, ProductKey, SegmentKey, Share)
        SELECT MixType, AccountKey, RegionKey, ProductKey, SegmentKey, Share FROM [plan].[fn_AllocationMix](@AsOf);

        CREATE TABLE #lrm_in (GroupId INT NOT NULL, CellRef INT NOT NULL, Weight DECIMAL(19,10) NOT NULL, TotalCents BIGINT NOT NULL);
        CREATE TABLE #lrm_out (GroupId INT NOT NULL, CellRef INT NOT NULL, Cents BIGINT NOT NULL);

        -- P&L: one group per (row, month); the cells are the account's mix rows, restricted to the row's region and product
        CREATE TABLE #pnl_group (GroupId INT IDENTITY(1,1) PRIMARY KEY, RowId INT, Idx INT, Cents BIGINT);
        INSERT INTO #pnl_group (RowId, Idx, Cents) SELECT RowId, Idx, Cents FROM #pnl;
        INSERT INTO #lrm_in (GroupId, CellRef, Weight, TotalCents)
        SELECT g.GroupId, m.CellRef, m.Share, g.Cents
        FROM #pnl_group g
        JOIN #pnl_row r ON r.RowId = g.RowId
        JOIN #mix m ON m.MixType = N'PnL' AND m.AccountKey = r.AccountKey
                   AND (r.RegionKey IS NULL OR m.RegionKey = r.RegionKey) AND (r.ProductKey IS NULL OR m.ProductKey = r.ProductKey)
        WHERE g.Cents > 0;
        IF EXISTS (SELECT 1 FROM #pnl_group g WHERE g.Cents > 0 AND NOT EXISTS (SELECT 1 FROM #lrm_in i WHERE i.GroupId = g.GroupId))
            THROW 50016, N'An amount cannot be allocated: the account has no actual history for that region and product.', 1;
        EXEC [plan].[usp_AllocateLargestRemainder];

        CREATE TABLE #fin (Idx INT, AccountKey INT, RegionKey INT, ProductKey INT, SegmentKey INT, Cents BIGINT);
        INSERT INTO #fin (Idx, AccountKey, RegionKey, ProductKey, SegmentKey, Cents)
        SELECT g.Idx, m.AccountKey, m.RegionKey, m.ProductKey, m.SegmentKey, o.Cents
        FROM #lrm_out o
        JOIN #pnl_group g ON g.GroupId = o.GroupId
        JOIN #mix m ON m.CellRef = o.CellRef
        WHERE o.Cents <> 0;

        /* ARR: allocate each flow to segments; roll the cells month by month so openings equal previous closings */
        TRUNCATE TABLE #lrm_in; TRUNCATE TABLE #lrm_out;
        CREATE TABLE #arr_group (GroupId INT IDENTITY(1,1) PRIMARY KEY, RowId INT, RegionKey INT, ProductKey INT, Idx INT, Series NVARCHAR(12), Cents BIGINT);
        INSERT INTO #arr_group (RowId, RegionKey, ProductKey, Idx, Series, Cents)
        SELECT a.RowId, r.RegionKey, r.ProductKey, a.Idx, a.Series, a.Cents
        FROM #arr a JOIN #arr_row r ON r.RowId = a.RowId
        WHERE (a.Series = N'open' AND a.Idx = 0) OR a.Series IN (N'newBusiness', N'expansion', N'contraction', N'churn');
        CREATE TABLE #arr_cell (RegionKey INT, ProductKey INT, SegmentKey INT, CellRef INT, Share DECIMAL(19,10),
                                PRIMARY KEY (RegionKey, ProductKey, SegmentKey));
        INSERT INTO #arr_cell (RegionKey, ProductKey, SegmentKey, CellRef, Share)
        SELECT RegionKey, ProductKey, SegmentKey, CellRef, Share FROM #mix WHERE MixType = N'Arr';
        IF EXISTS (SELECT 1 FROM #arr_row r WHERE NOT EXISTS (SELECT 1 FROM #arr_cell c WHERE c.RegionKey = r.RegionKey AND c.ProductKey = r.ProductKey))
            THROW 50016, N'An ARR row has a region and product without actual ARR history.', 1;
        INSERT INTO #lrm_in (GroupId, CellRef, Weight, TotalCents)
        SELECT g.GroupId, c.CellRef, c.Share, g.Cents
        FROM #arr_group g JOIN #arr_cell c ON c.RegionKey = g.RegionKey AND c.ProductKey = g.ProductKey
        WHERE g.Cents > 0;
        EXEC [plan].[usp_AllocateLargestRemainder];

        CREATE TABLE #flow (Idx INT, CellRef INT, Series NVARCHAR(12), Cents BIGINT);
        INSERT INTO #flow (Idx, CellRef, Series, Cents)
        SELECT g.Idx, o.CellRef, g.Series, o.Cents FROM #lrm_out o JOIN #arr_group g ON g.GroupId = o.GroupId;

        -- actual customers and ARR per cell at the as-of month give the average ARR per customer
        CREATE TABLE #base (CellRef INT PRIMARY KEY, Customers INT, ArrCents BIGINT);
        INSERT INTO #base (CellRef, Customers, ArrCents)
        SELECT c.CellRef, r.ClosingCustomers, CAST(ROUND(r.ClosingARR * 100, 0) AS BIGINT)
        FROM #arr_cell c
        JOIN [demo].[RecurringRevenue] r ON r.RegionKey = c.RegionKey AND r.ProductKey = c.ProductKey AND r.SegmentKey = c.SegmentKey
         AND r.DateKey = YEAR(@AsOf) * 10000 + MONTH(@AsOf) * 100 + DAY(@AsOf)
        JOIN [demo].[Scenario] s ON s.ScenarioKey = r.ScenarioKey AND s.ScenarioType = N'Actual';

        CREATE TABLE #cell (Idx INT NOT NULL, CellRef INT NOT NULL, OpenC BIGINT, NewC BIGINT, ExpC BIGINT, ConC BIGINT, ChurnC BIGINT, CloseC BIGINT,
                            OpenCust INT, NewCust INT, ChurnCust INT, CloseCust INT, PRIMARY KEY (Idx, CellRef));
        SET @Number = 0;
        WHILE @Number <= 11
        BEGIN
            INSERT INTO #cell (Idx, CellRef, OpenC, NewC, ExpC, ConC, ChurnC)
            SELECT @Number, c.CellRef,
                   CASE WHEN @Number = 0 THEN COALESCE((SELECT SUM(f.Cents) FROM #flow f WHERE f.CellRef = c.CellRef AND f.Idx = 0 AND f.Series = N'open'), 0)
                        ELSE (SELECT p.CloseC FROM #cell p WHERE p.Idx = @Number - 1 AND p.CellRef = c.CellRef) END,
                   COALESCE((SELECT SUM(f.Cents) FROM #flow f WHERE f.CellRef = c.CellRef AND f.Idx = @Number AND f.Series = N'newBusiness'), 0),
                   COALESCE((SELECT SUM(f.Cents) FROM #flow f WHERE f.CellRef = c.CellRef AND f.Idx = @Number AND f.Series = N'expansion'), 0),
                   COALESCE((SELECT SUM(f.Cents) FROM #flow f WHERE f.CellRef = c.CellRef AND f.Idx = @Number AND f.Series = N'contraction'), 0),
                   COALESCE((SELECT SUM(f.Cents) FROM #flow f WHERE f.CellRef = c.CellRef AND f.Idx = @Number AND f.Series = N'churn'), 0)
            FROM #arr_cell c;
            UPDATE #cell SET CloseC = OpenC + NewC + ExpC - ConC - ChurnC WHERE Idx = @Number;
            -- customers: closing = closing ARR / average ARR per customer at as-of; churned never above opening; bridge closes
            UPDATE x SET CloseCust = CASE WHEN b.Customers > 0 AND b.ArrCents > 0
                                          THEN CAST(ROUND(CAST(x.CloseC AS FLOAT) / (CAST(b.ArrCents AS FLOAT) / b.Customers), 0) AS INT) ELSE 0 END,
                         OpenCust = CASE WHEN @Number = 0 THEN b.Customers ELSE (SELECT p.CloseCust FROM #cell p WHERE p.Idx = @Number - 1 AND p.CellRef = x.CellRef) END
            FROM #cell x JOIN #base b ON b.CellRef = x.CellRef WHERE x.Idx = @Number;
            UPDATE x SET ChurnCust = CASE WHEN b.Customers > 0 AND b.ArrCents > 0
                    THEN LEAST(x.OpenCust, GREATEST(CAST(ROUND(CAST(x.ChurnC AS FLOAT) / (CAST(b.ArrCents AS FLOAT) / b.Customers), 0) AS INT),
                                                    x.OpenCust - x.CloseCust))
                    ELSE x.OpenCust END
            FROM #cell x JOIN #base b ON b.CellRef = x.CellRef WHERE x.Idx = @Number;
            UPDATE #cell SET NewCust = CloseCust - OpenCust + ChurnCust WHERE Idx = @Number;
            SET @Number += 1;
        END
        IF EXISTS (SELECT 1 FROM #cell WHERE CloseC < 0 OR NewCust < 0) THROW 50016, N'The ARR allocation produced a negative value.', 1;

        /* totals the procedure will return, and the checks against the payload */
        DECLARE @Revenue DECIMAL(18,2), @Ebitda DECIMAL(18,2), @ClosingArr DECIMAL(18,2), @ClosingCash DECIMAL(18,2);
        SELECT @Revenue = SUM(f.Cents) / 100.0 FROM #fin f JOIN [demo].[Account] a ON a.AccountKey = f.AccountKey WHERE a.IsRevenue = 1;
        SELECT @Ebitda = SUM(Ebitda) / 100.0 FROM #cash;
        SELECT @ClosingArr = SUM(CloseC) / 100.0 FROM #cell WHERE Idx = 11;
        SELECT @ClosingCash = Closing / 100.0 FROM #cash WHERE Idx = 11;

        -- EBITDA in the cash flow must equal revenue - COGS - opex of the P&L (EUR 1 per month)
        IF EXISTS (SELECT 1 FROM #cash c
                   JOIN (SELECT f.Idx, SUM(CASE WHEN a.IsRevenue = 1 THEN f.Cents
                                                WHEN a.AccountGroup IN (N'Cost of Goods Sold', N'Sales & Marketing', N'Research & Development', N'General & Administrative') THEN -f.Cents
                                                ELSE 0 END) AS PnlEbitda
                         FROM #fin f JOIN [demo].[Account] a ON a.AccountKey = f.AccountKey GROUP BY f.Idx) p ON p.Idx = c.Idx
                   WHERE ABS(c.Ebitda - p.PnlEbitda) > 100)
            THROW 50017, N'EBITDA in the cash flow differs from the P&L (revenue - COGS - opex) by more than EUR 1 in a month.', 1;

        IF ABS(@Revenue - TRY_CAST(JSON_VALUE(@PayloadJson, N'$.totals.revenue') AS DECIMAL(28,6))) > 1
           OR ABS(@Ebitda - TRY_CAST(JSON_VALUE(@PayloadJson, N'$.totals.ebitda') AS DECIMAL(28,6))) > 1
           OR ABS(@ClosingArr - TRY_CAST(JSON_VALUE(@PayloadJson, N'$.totals.closingArr') AS DECIMAL(28,6))) > 1
           OR ABS(@ClosingCash - TRY_CAST(JSON_VALUE(@PayloadJson, N'$.totals.closingCash') AS DECIMAL(28,6))) > 1
           OR JSON_VALUE(@PayloadJson, N'$.totals.revenue') IS NULL OR JSON_VALUE(@PayloadJson, N'$.totals.ebitda') IS NULL
           OR JSON_VALUE(@PayloadJson, N'$.totals.closingArr') IS NULL OR JSON_VALUE(@PayloadJson, N'$.totals.closingCash') IS NULL
        BEGIN
            SET @Message = CONCAT(N'The published totals differ from the payload totals by more than EUR 1: revenue ', @Revenue,
                                  N', EBITDA ', @Ebitda, N', closing ARR ', @ClosingArr, N', closing cash ', @ClosingCash, N'.');
            THROW 50018, @Message, 1;
        END

        -- step values behind forecast value added: Revenue and EBITDA are required for the Final step
        CREATE TABLE #step (Step NVARCHAR(12) NOT NULL, Metric NVARCHAR(10) NOT NULL, Idx INT NOT NULL, Cents BIGINT NOT NULL, PRIMARY KEY (Step, Metric, Idx));
        INSERT INTO #step (Step, Metric, Idx, Cents)
        SELECT s.[key], m.[key], CAST(v.[key] AS INT), CAST(ROUND(CAST(CAST(v.[value] AS FLOAT) AS DECIMAL(28,6)) * 100, 0) AS BIGINT)
        FROM OPENJSON(@PayloadJson, N'$.steps') s
        CROSS APPLY OPENJSON(s.[value]) m
        CROSS APPLY OPENJSON(m.[value]) v
        WHERE TRY_CAST(v.[value] AS FLOAT) IS NOT NULL AND CAST(v.[key] AS INT) BETWEEN 0 AND 11;
        IF EXISTS (SELECT 1 FROM #step WHERE Step NOT IN (N'Naive', N'Statistical', N'DriversOnly', N'Final') OR Metric NOT IN (N'Revenue', N'EBITDA', N'ARR'))
           OR EXISTS (SELECT 1 FROM #step GROUP BY Step, Metric HAVING COUNT(*) <> 12)
           OR (SELECT COUNT(*) FROM #step WHERE Step = N'Final' AND Metric IN (N'Revenue', N'EBITDA')) <> 24
            THROW 50019, N'The steps need 12 values per metric, and the Final step needs Revenue and EBITDA.', 1;

        /* (5) write the published tables */
        EXEC [plan].[usp_RemovePublishedRows] @VersionId = @VersionId;

        INSERT INTO [plan].[PublishedFinancials] (VersionId, DateKey, AccountKey, DepartmentKey, RegionKey, ProductKey, SegmentKey, Amount)
        SELECT @VersionId, mo.DateKey, f.AccountKey, a.DepartmentKey, f.RegionKey, f.ProductKey, f.SegmentKey, SUM(f.Cents) / 100.0
        FROM #fin f JOIN #months mo ON mo.Idx = f.Idx JOIN [demo].[Account] a ON a.AccountKey = f.AccountKey
        GROUP BY mo.DateKey, f.AccountKey, a.DepartmentKey, f.RegionKey, f.ProductKey, f.SegmentKey
        HAVING SUM(f.Cents) <> 0;

        INSERT INTO [plan].[PublishedRecurringRevenue] (VersionId, DateKey, RegionKey, ProductKey, SegmentKey, OpeningARR, NewBusinessARR,
               ExpansionARR, ContractionARR, ChurnedARR, ClosingARR, OpeningCustomers, NewCustomers, ChurnedCustomers, ClosingCustomers)
        SELECT @VersionId, mo.DateKey, ac.RegionKey, ac.ProductKey, ac.SegmentKey, x.OpenC / 100.0, x.NewC / 100.0, x.ExpC / 100.0,
               x.ConC / 100.0, x.ChurnC / 100.0, x.CloseC / 100.0, x.OpenCust, x.NewCust, x.ChurnCust, x.CloseCust
        FROM #cell x JOIN #arr_cell ac ON ac.CellRef = x.CellRef JOIN #months mo ON mo.Idx = x.Idx;

        INSERT INTO [plan].[PublishedHeadcount] (VersionId, DateKey, DepartmentKey, Headcount)
        SELECT @VersionId, mo.DateKey, h.DepartmentKey, h.Headcount FROM #hc h JOIN #months mo ON mo.Idx = h.Idx;

        INSERT INTO [plan].[PublishedCashFlow] (VersionId, DateKey, OpeningCash, EBITDA, CashTaxes, InterestIncome, ChangeInWorkingCapital,
               OperatingCashFlow, CapitalExpenditure, FreeCashFlow, ClosingCash)
        SELECT @VersionId, mo.DateKey, c.Opening / 100.0, c.Ebitda / 100.0, c.Taxes / 100.0, c.Interest / 100.0, c.Wc / 100.0,
               c.Ocf / 100.0, c.Capex / 100.0, c.Fcf / 100.0, c.Closing / 100.0
        FROM #cash c JOIN #months mo ON mo.Idx = c.Idx;

        INSERT INTO [plan].[PublishedStepValue] (VersionId, DateKey, Metric, Step, Value)
        SELECT @VersionId, mo.DateKey, s.Metric, s.Step, s.Cents / 100.0 FROM #step s JOIN #months mo ON mo.Idx = s.Idx;

        /* (6) mark as published */
        UPDATE [plan].[ForecastVersion]
        SET [Status] = N'Published', PublishedAtUtc = SYSUTCDATETIME(), PublishedBy = @PublishedBy, UpdatedAtUtc = SYSUTCDATETIME(),
            ForecastCase = COALESCE(JSON_VALUE(@PayloadJson, N'$.forecastCase'), ForecastCase),
            EngineVersion = LEFT(JSON_VALUE(@PayloadJson, N'$.engineVersion'), 20)
        WHERE VersionId = @VersionId;

        /* (7) keep only the newest visitor versions; official and seed versions are never archived */
        DECLARE @Keep INT = COALESCE(TRY_CAST((SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = N'Publish.KeepVisitorVersions') AS INT), 20);
        CREATE TABLE #old (VersionId INT NOT NULL PRIMARY KEY);
        INSERT INTO #old (VersionId)
        SELECT VersionId FROM (SELECT VersionId, ROW_NUMBER() OVER (ORDER BY PublishedAtUtc DESC, VersionId DESC) AS Rn
                               FROM [plan].[ForecastVersion] WHERE [Status] = N'Published' AND IsOfficial = 0 AND IsSeed = 0) r
        WHERE Rn > @Keep;
        DECLARE @Old INT;
        DECLARE old_cursor CURSOR LOCAL FAST_FORWARD FOR SELECT VersionId FROM #old;
        OPEN old_cursor; FETCH NEXT FROM old_cursor INTO @Old;
        WHILE @@FETCH_STATUS = 0
        BEGIN
            EXEC [plan].[usp_RemovePublishedRows] @VersionId = @Old;
            UPDATE [plan].[ForecastVersion] SET [Status] = N'Archived', UpdatedAtUtc = SYSUTCDATETIME() WHERE VersionId = @Old;
            FETCH NEXT FROM old_cursor INTO @Old;
        END
        CLOSE old_cursor; DEALLOCATE old_cursor;

        COMMIT TRANSACTION;

        SELECT @Revenue AS Revenue, @Ebitda AS Ebitda, @ClosingArr AS ClosingArr, @ClosingCash AS ClosingCash;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

/* ------------------------------------------------------------------------------------------------
   Archive: removes a visitor version from rpt (the published rows are deleted, the version row is kept).
   Official versions are never archived. A visitor can archive only a version of their own session;
   db_owner and role_jobs (cleanup) can archive any visitor version.
   ------------------------------------------------------------------------------------------------ */
CREATE PROCEDURE [plan].[usp_ArchiveVersion]
    @VersionId INT,
    @SessionId UNIQUEIDENTIFIER
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @Privileged BIT = CASE WHEN IS_MEMBER(N'db_owner') = 1 OR IS_MEMBER(N'role_jobs') = 1 THEN 1 ELSE 0 END;
    DECLARE @Status NVARCHAR(10), @IsOfficial BIT, @Owner UNIQUEIDENTIFIER;

    BEGIN TRY
        BEGIN TRANSACTION;
        SELECT @Status = [Status], @IsOfficial = IsOfficial, @Owner = SessionId
        FROM [plan].[ForecastVersion] WITH (UPDLOCK, HOLDLOCK) WHERE VersionId = @VersionId;
        IF @Status IS NULL THROW 50021, N'Version not found.', 1;
        IF @IsOfficial = 1 THROW 50022, N'Official versions are never archived.', 1;
        IF @Privileged = 0 AND (@SessionId IS NULL OR @Owner IS NULL OR @Owner <> @SessionId)
            THROW 50023, N'The version belongs to another session.', 1;
        IF @Status <> N'Published' THROW 50024, N'Only a published version can be archived.', 1;

        EXEC [plan].[usp_RemovePublishedRows] @VersionId = @VersionId;
        UPDATE [plan].[ForecastVersion] SET [Status] = N'Archived', UpdatedAtUtc = SYSUTCDATETIME() WHERE VersionId = @VersionId;
        COMMIT TRANSACTION;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO
