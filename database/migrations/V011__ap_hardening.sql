-- V011: database-level hardening of the ap schema (milestone 1.4, step 0a). The API already checked these rules; now the
-- database enforces them too, so a bug or a stolen app identity cannot rewrite posted invoices.
--   1. A trigger on ap.Invoice and ap.InvoiceLine rejects INSERT of a non-draft invoice, and UPDATE or DELETE of a row whose
--      invoice is not Draft, unless the change comes from ap.usp_PostInvoice, ap.usp_ReverseInvoice or ap.usp_Cleanup.
--   2. role_invoices may not update Status, Source, PostingDateKey or PostedAtUtc directly.
-- How "comes from a procedure" is decided: the procedures call ap.usp_GuardOpen, which stores a fresh GUID in
-- SESSION_CONTEXT(N'ap_guard') and in the private table ap.ProcGuard (one row per session id). The trigger lets a change
-- through only when both match. No role has any right on ap.ProcGuard or on the two guard procedures, so an app cannot fake
-- the guard by setting SESSION_CONTEXT itself. The row is written inside the procedure's transaction: an error or a rollback
-- removes it.
-- Errors 50141 (invoice) and 50142 (invoice line).

CREATE TABLE [ap].[ProcGuard] (
    SessionId    INT              NOT NULL CONSTRAINT PK_ap_ProcGuard PRIMARY KEY,   -- @@SPID
    Token        UNIQUEIDENTIFIER NOT NULL,
    CreatedAtUtc DATETIME2(0)     NOT NULL CONSTRAINT DF_ap_ProcGuard_Created DEFAULT SYSUTCDATETIME()
);
GO

CREATE PROCEDURE [ap].[usp_GuardOpen]
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Token UNIQUEIDENTIFIER = NEWID();
    DELETE FROM [ap].[ProcGuard] WHERE SessionId = @@SPID;
    INSERT INTO [ap].[ProcGuard] (SessionId, Token) VALUES (@@SPID, @Token);
    EXEC sys.sp_set_session_context @key = N'ap_guard', @value = @Token;
END
GO

CREATE PROCEDURE [ap].[usp_GuardClose]
AS
BEGIN
    SET NOCOUNT ON;
    DELETE FROM [ap].[ProcGuard] WHERE SessionId = @@SPID;
    EXEC sys.sp_set_session_context @key = N'ap_guard', @value = NULL;
END
GO

/* ------------------------------------------------------------------ the triggers */
CREATE TRIGGER [ap].[trg_Invoice_Guard] ON [ap].[Invoice]
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Open BIT = CASE WHEN EXISTS (
        SELECT 1 FROM [ap].[ProcGuard] g WHERE g.SessionId = @@SPID AND g.Token = TRY_CAST(SESSION_CONTEXT(N'ap_guard') AS UNIQUEIDENTIFIER)
    ) THEN 1 ELSE 0 END;
    IF @Open = 1 RETURN;
    -- UPDATE or DELETE: the row as it was before must be a draft. DELETE has no inserted rows, UPDATE has both.
    IF EXISTS (SELECT 1 FROM deleted WHERE [Status] <> N'Draft')
        THROW 50141, N'Posted and reversed invoices cannot be changed or deleted. They change only through ap.usp_PostInvoice, ap.usp_ReverseInvoice and ap.usp_Cleanup.', 1;
    -- INSERT: a new invoice must start as a draft (it becomes Posted only through ap.usp_PostInvoice).
    IF NOT EXISTS (SELECT 1 FROM deleted) AND EXISTS (SELECT 1 FROM inserted WHERE [Status] <> N'Draft')
        THROW 50141, N'A new invoice must be a draft. It is posted only through ap.usp_PostInvoice.', 1;
END
GO

CREATE TRIGGER [ap].[trg_InvoiceLine_Guard] ON [ap].[InvoiceLine]
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Open BIT = CASE WHEN EXISTS (
        SELECT 1 FROM [ap].[ProcGuard] g WHERE g.SessionId = @@SPID AND g.Token = TRY_CAST(SESSION_CONTEXT(N'ap_guard') AS UNIQUEIDENTIFIER)
    ) THEN 1 ELSE 0 END;
    IF @Open = 1 RETURN;
    IF EXISTS (SELECT 1 FROM deleted d JOIN [ap].[Invoice] i ON i.InvoiceId = d.InvoiceId WHERE i.[Status] <> N'Draft')
        OR EXISTS (SELECT 1 FROM inserted n JOIN [ap].[Invoice] i ON i.InvoiceId = n.InvoiceId WHERE i.[Status] <> N'Draft')
        THROW 50142, N'The lines of a posted or reversed invoice cannot be added, changed or deleted.', 1;
END
GO

/* ------------------------------------------------------------------ the two procedures that change non-draft rows */
ALTER PROCEDURE [ap].[usp_ReverseInvoice]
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
        EXEC [ap].[usp_GuardOpen];   -- the status of a posted invoice may change only from here
        UPDATE [ap].[Invoice] SET [Status] = N'Reversed' WHERE InvoiceId = @InvoiceId;
        EXEC [ap].[usp_GuardClose];
        COMMIT TRANSACTION;
        SELECT @Entry AS JournalEntryId;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

ALTER PROCEDURE [ap].[usp_Cleanup]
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

        EXEC [ap].[usp_GuardOpen];   -- visitor invoices of any status may be deleted from here
        DELETE jl FROM [ap].[JournalLine] jl JOIN [ap].[JournalEntry] je ON je.JournalEntryId = jl.JournalEntryId JOIN #doomed d ON d.InvoiceId = je.InvoiceId;
        DELETE je FROM [ap].[JournalEntry] je JOIN #doomed d ON d.InvoiceId = je.InvoiceId;
        DELETE l FROM [ap].[InvoiceLine] l JOIN #doomed d ON d.InvoiceId = l.InvoiceId;
        DELETE i FROM [ap].[Invoice] i JOIN #doomed d ON d.InvoiceId = i.InvoiceId;
        EXEC [ap].[usp_GuardClose];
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

/* ------------------------------------------------------------------ column rights */
DENY UPDATE ([Status], [Source], PostingDateKey, PostedAtUtc) ON [ap].[Invoice] TO [role_invoices];
GO
