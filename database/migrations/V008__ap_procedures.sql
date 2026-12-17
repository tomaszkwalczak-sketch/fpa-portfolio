-- V008: ap procedures (docs/DATA_CONTRACT.md section 3.4). The journal tables are written only here.
--   ap.usp_PostInvoice     creates a balanced entry: debit each line's P&L account (net EUR), debit 1420 input VAT, credit 2010
--   ap.usp_ReverseInvoice  creates the mirror entry and sets Status = Reversed
--   ap.usp_Cleanup         deletes old visitor invoices; never deletes Source = 'Seed'
-- Posting date: today (UTC), inside the open period (after the as-of month). The optional @PostingDate is accepted only
-- for Source = 'Seed' invoices and only from db_owner or role_jobs; any other caller who passes it is rejected.
-- Errors 50101-50130. Any error rolls the whole procedure back.

CREATE PROCEDURE [ap].[usp_PostInvoice]
    @InvoiceId   INT,
    @SessionId   UNIQUEIDENTIFIER,
    @PostingDate DATE = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @Privileged BIT = CASE WHEN IS_MEMBER(N'db_owner') = 1 OR IS_MEMBER(N'role_jobs') = 1 THEN 1 ELSE 0 END;
    DECLARE @Status NVARCHAR(10), @Source NVARCHAR(10), @Owner UNIQUEIDENTIFIER;
    DECLARE @Gross DECIMAL(18,2), @TaxLcy DECIMAL(18,2), @Fx DECIMAL(9,6);
    DECLARE @Date DATE, @DateKey INT, @AsOf DATE, @PostedAt DATETIME2(0);
    DECLARE @Entry INT, @Number INT, @Net DECIMAL(18,2), @Tax DECIMAL(18,2), @Debits DECIMAL(18,2), @Credits DECIMAL(18,2);

    BEGIN TRY
        BEGIN TRANSACTION;

        SELECT @Status = [Status], @Source = [Source], @Owner = SessionId, @Gross = GrossAmount, @TaxLcy = TaxAmountLcy, @Fx = FxRate
        FROM [ap].[Invoice] WITH (UPDLOCK, HOLDLOCK) WHERE InvoiceId = @InvoiceId;
        IF @Status IS NULL THROW 50101, N'Invoice not found.', 1;
        IF @Status <> N'Draft' THROW 50102, N'Only a draft invoice can be posted.', 1;

        DECLARE @SeedByPrivileged BIT = CASE WHEN @Source = N'Seed' AND @Privileged = 1 THEN 1 ELSE 0 END;
        IF @PostingDate IS NOT NULL AND @SeedByPrivileged = 0
            THROW 50103, N'A posting date can only be set for seed invoices by db_owner or role_jobs. Other invoices post today.', 1;
        IF @SeedByPrivileged = 0 AND (@SessionId IS NULL OR @Owner IS NULL OR @Owner <> @SessionId)
            THROW 50104, N'The invoice belongs to another session.', 1;

        SET @Date = COALESCE(@PostingDate, CAST(SYSUTCDATETIME() AS DATE));
        SELECT @AsOf = ActualsThrough FROM [demo].[SyntheticDataNotice];
        IF @Date <= @AsOf THROW 50105, N'The posting date must be inside the open period, after the as-of month.', 1;
        SET @DateKey = YEAR(@Date) * 10000 + MONTH(@Date) * 100 + DAY(@Date);
        IF NOT EXISTS (SELECT 1 FROM [demo].[Date] WHERE DateKey = @DateKey) THROW 50106, N'The posting date is outside the Date table.', 1;
        SET @PostedAt = CASE WHEN @PostingDate IS NULL THEN SYSUTCDATETIME() ELSE DATEADD(HOUR, 12, CAST(@Date AS DATETIME2(0))) END;

        IF NOT EXISTS (SELECT 1 FROM [ap].[InvoiceLine] WHERE InvoiceId = @InvoiceId) THROW 50107, N'The invoice has no lines.', 1;
        SELECT @Net = SUM(NetAmount) FROM [ap].[InvoiceLine] WHERE InvoiceId = @InvoiceId;
        SET @Tax = ROUND(@TaxLcy / @Fx, 2);
        IF @Net + @Tax <> @Gross
            THROW 50108, N'The entry does not balance: net lines plus tax (debits) differ from the gross amount (credit).', 1;

        INSERT INTO [ap].[JournalEntry] (InvoiceId, PostingDateKey, EntryType, PostedAtUtc) VALUES (@InvoiceId, @DateKey, N'Post', @PostedAt);
        SET @Entry = SCOPE_IDENTITY();

        INSERT INTO [ap].[JournalLine] (JournalEntryId, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Debit, Credit)
        SELECT @Entry, l.LineNumber, a.AccountCode, l.AccountKey, l.DepartmentKey, l.RegionKey, l.NetAmount, 0
        FROM [ap].[InvoiceLine] l JOIN [demo].[Account] a ON a.AccountKey = l.AccountKey WHERE l.InvoiceId = @InvoiceId;
        SELECT @Number = MAX(LineNumber) FROM [ap].[JournalLine] WHERE JournalEntryId = @Entry;
        IF @Tax > 0
        BEGIN
            SET @Number += 1;
            INSERT INTO [ap].[JournalLine] (JournalEntryId, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Debit, Credit)
            VALUES (@Entry, @Number, N'1420', NULL, NULL, NULL, @Tax, 0);
        END
        SET @Number += 1;
        INSERT INTO [ap].[JournalLine] (JournalEntryId, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Debit, Credit)
        VALUES (@Entry, @Number, N'2010', NULL, NULL, NULL, 0, @Gross);

        SELECT @Debits = SUM(Debit), @Credits = SUM(Credit) FROM [ap].[JournalLine] WHERE JournalEntryId = @Entry;
        IF @Debits <> @Credits THROW 50108, N'The entry does not balance: total debits differ from total credits.', 1;

        UPDATE [ap].[Invoice] SET [Status] = N'Posted', PostingDateKey = @DateKey, PostedAtUtc = @PostedAt WHERE InvoiceId = @InvoiceId;
        COMMIT TRANSACTION;
        SELECT @Entry AS JournalEntryId;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

CREATE PROCEDURE [ap].[usp_ReverseInvoice]
    @InvoiceId   INT,
    @SessionId   UNIQUEIDENTIFIER,
    @Reason      NVARCHAR(200),
    @PostingDate DATE = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @Privileged BIT = CASE WHEN IS_MEMBER(N'db_owner') = 1 OR IS_MEMBER(N'role_jobs') = 1 THEN 1 ELSE 0 END;
    DECLARE @Status NVARCHAR(10), @Source NVARCHAR(10), @Owner UNIQUEIDENTIFIER, @OriginalDateKey INT;
    DECLARE @Date DATE, @DateKey INT, @AsOf DATE, @PostedAt DATETIME2(0), @Original INT, @Entry INT;

    BEGIN TRY
        BEGIN TRANSACTION;

        SELECT @Status = [Status], @Source = [Source], @Owner = SessionId, @OriginalDateKey = PostingDateKey
        FROM [ap].[Invoice] WITH (UPDLOCK, HOLDLOCK) WHERE InvoiceId = @InvoiceId;
        IF @Status IS NULL THROW 50111, N'Invoice not found.', 1;
        IF @Status <> N'Posted' THROW 50112, N'Only a posted invoice can be reversed.', 1;
        IF @Reason IS NULL OR LEN(LTRIM(RTRIM(@Reason))) = 0 THROW 50113, N'A reason is required.', 1;

        DECLARE @SeedByPrivileged BIT = CASE WHEN @Source = N'Seed' AND @Privileged = 1 THEN 1 ELSE 0 END;
        IF @PostingDate IS NOT NULL AND @SeedByPrivileged = 0
            THROW 50103, N'A posting date can only be set for seed invoices by db_owner or role_jobs. Other invoices post today.', 1;
        IF @SeedByPrivileged = 0 AND (@SessionId IS NULL OR @Owner IS NULL OR @Owner <> @SessionId)
            THROW 50104, N'The invoice belongs to another session.', 1;

        SET @Date = COALESCE(@PostingDate, CAST(SYSUTCDATETIME() AS DATE));
        SELECT @AsOf = ActualsThrough FROM [demo].[SyntheticDataNotice];
        IF @Date <= @AsOf THROW 50105, N'The posting date must be inside the open period, after the as-of month.', 1;
        SET @DateKey = YEAR(@Date) * 10000 + MONTH(@Date) * 100 + DAY(@Date);
        IF NOT EXISTS (SELECT 1 FROM [demo].[Date] WHERE DateKey = @DateKey) THROW 50106, N'The posting date is outside the Date table.', 1;
        IF @DateKey < @OriginalDateKey THROW 50114, N'The reversal cannot be dated before the original posting.', 1;
        SET @PostedAt = CASE WHEN @PostingDate IS NULL THEN SYSUTCDATETIME() ELSE DATEADD(HOUR, 12, CAST(@Date AS DATETIME2(0))) END;

        SELECT @Original = JournalEntryId FROM [ap].[JournalEntry] WHERE InvoiceId = @InvoiceId AND EntryType = N'Post';
        IF @Original IS NULL THROW 50115, N'The original journal entry was not found.', 1;

        INSERT INTO [ap].[JournalEntry] (InvoiceId, PostingDateKey, EntryType, Reason, PostedAtUtc)
        VALUES (@InvoiceId, @DateKey, N'Reversal', LEFT(LTRIM(RTRIM(@Reason)), 200), @PostedAt);
        SET @Entry = SCOPE_IDENTITY();

        INSERT INTO [ap].[JournalLine] (JournalEntryId, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Debit, Credit)
        SELECT @Entry, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Credit, Debit   -- the mirror: debit and credit swapped
        FROM [ap].[JournalLine] WHERE JournalEntryId = @Original;

        IF (SELECT SUM(Debit) - SUM(Credit) FROM [ap].[JournalLine] WHERE JournalEntryId = @Entry) <> 0
            THROW 50108, N'The reversal does not balance.', 1;
        UPDATE [ap].[Invoice] SET [Status] = N'Reversed' WHERE InvoiceId = @InvoiceId;
        COMMIT TRANSACTION;
        SELECT @Entry AS JournalEntryId;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

-- Deletes visitor invoices older than 30 days or beyond the newest 300 (settings Ap.Cleanup.MaxAgeDays / Ap.Cleanup.KeepNewest).
-- Rows with Source = 'Seed' are never touched. Returns the number of invoices deleted.
CREATE PROCEDURE [ap].[usp_Cleanup]
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @MaxAgeDays INT = COALESCE(TRY_CAST((SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = N'Ap.Cleanup.MaxAgeDays') AS INT), 30);
    DECLARE @KeepNewest INT = COALESCE(TRY_CAST((SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = N'Ap.Cleanup.KeepNewest') AS INT), 300);

    BEGIN TRY
        BEGIN TRANSACTION;
        CREATE TABLE #doomed (InvoiceId INT NOT NULL PRIMARY KEY);
        INSERT INTO #doomed (InvoiceId)
        SELECT InvoiceId
        FROM (SELECT InvoiceId, CreatedAtUtc, ROW_NUMBER() OVER (ORDER BY CreatedAtUtc DESC, InvoiceId DESC) AS Rn
              FROM [ap].[Invoice] WHERE [Source] <> N'Seed') v
        WHERE CreatedAtUtc < DATEADD(DAY, -@MaxAgeDays, SYSUTCDATETIME()) OR Rn > @KeepNewest;

        DELETE jl FROM [ap].[JournalLine] jl JOIN [ap].[JournalEntry] je ON je.JournalEntryId = jl.JournalEntryId JOIN #doomed d ON d.InvoiceId = je.InvoiceId;
        DELETE je FROM [ap].[JournalEntry] je JOIN #doomed d ON d.InvoiceId = je.InvoiceId;
        DELETE l FROM [ap].[InvoiceLine] l JOIN #doomed d ON d.InvoiceId = l.InvoiceId;
        DELETE i FROM [ap].[Invoice] i JOIN #doomed d ON d.InvoiceId = i.InvoiceId;
        DECLARE @Deleted INT = (SELECT COUNT(*) FROM #doomed);
        COMMIT TRANSACTION;
        SELECT @Deleted AS InvoicesDeleted;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO
