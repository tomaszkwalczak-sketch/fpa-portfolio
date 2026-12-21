-- V022: AI Invoice Studio (Phase 5, milestone I1; docs/AI_INVOICES.md). All changes are additive, the contract stays v1.
--   1. ap.BalanceSheetAccount: 2220 Output VAT (reverse charge), 2310 Employee reimbursements.
--   2. ap.Invoice: DocType, PaidBy, VatTreatment, AcceptedMissingJson, DuplicateReason, VatCheckJson (defaults describe every existing invoice).
--   3. ap.usp_PostInvoice (same name and signature): four posting cases, and the approval limit for visitor invoices.
--        Deductible        debit expense (net), 1420 VAT               credit 2010 or 2310 (gross)
--        NonDeductible     debit expense (net + its share of the VAT)  credit 2010 or 2310 (gross)
--        ReverseCharge     debit expense (net), 1420 VAT               credit 2220 (same VAT), 2010 or 2310 (net)
--        The credit goes to 2310 when PaidBy = 'Employee', otherwise to 2010. Reverse-charge VAT = sum of each line's net x its TaxRate.
--      Errors added: 50116 (limit), 50117 (a reverse-charge invoice must show no VAT).
--   4. ap.usp_Cleanup (same name): also deletes the visitor vendors that the deleted invoices leave without any invoice. Same first result column.
--   5. New procedure ap.usp_EnsureVendor (EXECUTE for role_invoices): returns the vendor with that normalised name or creates a visitor vendor
--      (IsSeed = 0). role_invoices gets no INSERT right on ap.Vendor.
--   6. rpt.ApVendor, rpt.ApInvoice, rpt.ApInvoiceLine, rpt.OpenInvoices get "...Shown" columns: the text a public reader may see.
--      Visitor uploads show "Visitor upload", "... " + the last 4 characters of the number, "(hidden)"; everything else shows the real text.
--   7. rpt.OpenInvoices no longer lists receipts paid by an employee (there is no bank payment to a vendor to match).
--   8. plan.Setting: Ap.ApprovalLimitEur (50000), Ap.AiDailyCap (20), Ap.AiDailyBudgetUsd (0.60), Ap.AiPerSessionHour (5), Ap.AiPerNetworkDay (15).
-- The subaccount of a payable (2010-0043, 2310-0042) is derived by the app from the vendor or invoice id: no column.

/* ------------------------------------------------------------------ 1. accounts */
INSERT INTO [ap].[BalanceSheetAccount] (LedgerAccountCode, LedgerAccountName)
VALUES (N'2220', N'Output VAT (reverse charge)'), (N'2310', N'Employee reimbursements');
GO

/* ------------------------------------------------------------------ 2. invoice columns */
ALTER TABLE [ap].[Invoice] ADD
    DocType             NVARCHAR(10)  NOT NULL CONSTRAINT DF_ap_Invoice_DocType DEFAULT N'Invoice',
    PaidBy              NVARCHAR(10)  NOT NULL CONSTRAINT DF_ap_Invoice_PaidBy DEFAULT N'Company',
    VatTreatment        NVARCHAR(14)  NOT NULL CONSTRAINT DF_ap_Invoice_VatTreatment DEFAULT N'Deductible',
    AcceptedMissingJson NVARCHAR(MAX) NULL,
    DuplicateReason     NVARCHAR(200) NULL,
    VatCheckJson        NVARCHAR(MAX) NULL;
GO
ALTER TABLE [ap].[Invoice] ADD
    CONSTRAINT CK_ap_Invoice_DocType      CHECK (DocType IN (N'Invoice', N'Receipt')),
    CONSTRAINT CK_ap_Invoice_PaidBy       CHECK (PaidBy IN (N'Company', N'Employee')),
    CONSTRAINT CK_ap_Invoice_VatTreatment CHECK (VatTreatment IN (N'Deductible', N'NonDeductible', N'ReverseCharge'));
GO

/* ------------------------------------------------------------------ 8. settings */
INSERT INTO [plan].[Setting] (SettingKey, SettingValue, [Description])
VALUES (N'Ap.ApprovalLimitEur',  N'50000', N'AI Invoice Studio: a visitor invoice with a net amount above this (EUR) cannot be posted; it needs management board sign-off.'),
       (N'Ap.AiDailyCap',        N'20',    N'AI Invoice Studio: real uploads (two AI calls each) per UTC day, all visitors together. The stored sample results never count.'),
       (N'Ap.AiDailyBudgetUsd',  N'0.60',  N'AI Invoice Studio: AI spend per UTC day in US dollars, all visitors together (worst case is reserved before each call).'),
       (N'Ap.AiPerSessionHour',  N'5',     N'AI Invoice Studio: real uploads per session per hour.'),
       (N'Ap.AiPerNetworkDay',   N'15',    N'AI Invoice Studio: real uploads per network address (salted hash) per UTC day.');
GO

/* ------------------------------------------------------------------ 3. posting */
ALTER PROCEDURE [ap].[usp_PostInvoice]
    @InvoiceId   INT,
    @SessionId   UNIQUEIDENTIFIER,
    @PostingDate DATE = NULL
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @Privileged BIT = CASE WHEN IS_MEMBER(N'db_owner') = 1 OR IS_MEMBER(N'role_jobs') = 1 THEN 1 ELSE 0 END;
    DECLARE @Status NVARCHAR(10), @Source NVARCHAR(10), @Owner UNIQUEIDENTIFIER, @Vat NVARCHAR(14), @PaidBy NVARCHAR(10);
    DECLARE @Gross DECIMAL(18,2), @TaxLcy DECIMAL(18,2), @NetLcy DECIMAL(18,2), @NetHeaderEur DECIMAL(18,2), @NetForLimit DECIMAL(18,2), @Fx DECIMAL(9,6);
    DECLARE @Date DATE, @DateKey INT, @AsOf DATE, @PostedAt DATETIME2(0);
    DECLARE @Entry INT, @Number INT, @Net DECIMAL(18,2), @Tax DECIMAL(18,2), @RcVat DECIMAL(18,2), @Debits DECIMAL(18,2), @Credits DECIMAL(18,2);
    DECLARE @Limit DECIMAL(18,2), @Message NVARCHAR(200), @PayableCode NVARCHAR(6);

    BEGIN TRY
        BEGIN TRANSACTION;

        SELECT @Status = [Status], @Source = [Source], @Owner = SessionId, @Gross = GrossAmount, @TaxLcy = TaxAmountLcy, @NetLcy = NetAmountLcy, @Fx = FxRate,
               @Vat = VatTreatment, @PaidBy = PaidBy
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

        -- Approval limit (visitor invoices only; seed invoices are exempt). The net amount in EUR is the larger of the line total
        -- (stored in EUR) and the header net converted at the invoice's own rate (FxRate, the rate of the invoice date), so lines
        -- that understate the document cannot get under the limit.
        IF @Source <> N'Seed'
        BEGIN
            SET @NetHeaderEur = ROUND(@NetLcy / @Fx, 2);
            SET @NetForLimit = CASE WHEN @NetHeaderEur > @Net THEN @NetHeaderEur ELSE @Net END;
            SET @Limit = COALESCE(TRY_CAST((SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = N'Ap.ApprovalLimitEur') AS DECIMAL(18,2)), 50000);
            IF @NetForLimit > @Limit
            BEGIN
                SET @Message = N'Invoices above EUR ' + FORMAT(@Limit, N'N0', N'en-US') + N' require management board sign-off.';
                THROW 50116, @Message, 1;
            END
        END

        IF @Vat = N'ReverseCharge' AND @TaxLcy <> 0
            THROW 50117, N'A reverse-charge invoice must show no VAT.', 1;
        IF @Net + @Tax <> @Gross
            THROW 50108, N'The entry does not balance: net lines plus tax (debits) differ from the gross amount (credit).', 1;

        INSERT INTO [ap].[JournalEntry] (InvoiceId, PostingDateKey, EntryType, PostedAtUtc) VALUES (@InvoiceId, @DateKey, N'Post', @PostedAt);
        SET @Entry = SCOPE_IDENTITY();

        -- Expense lines. With a non-deductible VAT its amount goes to the cost, shared by net amount; the rounding rest goes to the last line.
        CREATE TABLE #Expense (LineNumber INT NOT NULL PRIMARY KEY, Debit DECIMAL(18,2) NOT NULL);
        INSERT INTO #Expense (LineNumber, Debit)
        SELECT LineNumber, NetAmount + CASE WHEN @Vat = N'NonDeductible' AND @Net <> 0 THEN ROUND(@Tax * NetAmount / @Net, 2) ELSE 0 END
        FROM [ap].[InvoiceLine] WHERE InvoiceId = @InvoiceId;
        IF @Vat = N'NonDeductible'
            UPDATE #Expense SET Debit = Debit + (@Net + @Tax - (SELECT SUM(Debit) FROM #Expense))
            WHERE LineNumber = (SELECT MAX(LineNumber) FROM #Expense);

        INSERT INTO [ap].[JournalLine] (JournalEntryId, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Debit, Credit)
        SELECT @Entry, l.LineNumber, a.AccountCode, l.AccountKey, l.DepartmentKey, l.RegionKey, x.Debit, 0
        FROM [ap].[InvoiceLine] l
        JOIN #Expense x ON x.LineNumber = l.LineNumber
        JOIN [demo].[Account] a ON a.AccountKey = l.AccountKey WHERE l.InvoiceId = @InvoiceId;
        SELECT @Number = MAX(LineNumber) FROM [ap].[JournalLine] WHERE JournalEntryId = @Entry;

        IF @Vat = N'Deductible' AND @Tax > 0
        BEGIN
            SET @Number += 1;
            INSERT INTO [ap].[JournalLine] (JournalEntryId, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Debit, Credit)
            VALUES (@Entry, @Number, N'1420', NULL, NULL, NULL, @Tax, 0);
        END
        IF @Vat = N'ReverseCharge'
        BEGIN
            SELECT @RcVat = SUM(ROUND(NetAmount * TaxRate, 2)) FROM [ap].[InvoiceLine] WHERE InvoiceId = @InvoiceId;
            IF @RcVat > 0
            BEGIN
                SET @Number += 1;
                INSERT INTO [ap].[JournalLine] (JournalEntryId, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Debit, Credit)
                VALUES (@Entry, @Number, N'1420', NULL, NULL, NULL, @RcVat, 0);
                SET @Number += 1;
                INSERT INTO [ap].[JournalLine] (JournalEntryId, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Debit, Credit)
                VALUES (@Entry, @Number, N'2220', NULL, NULL, NULL, 0, @RcVat);
            END
        END
        SET @PayableCode = CASE WHEN @PaidBy = N'Employee' THEN N'2310' ELSE N'2010' END;
        SET @Number += 1;
        INSERT INTO [ap].[JournalLine] (JournalEntryId, LineNumber, LedgerAccountCode, AccountKey, DepartmentKey, RegionKey, Debit, Credit)
        VALUES (@Entry, @Number, @PayableCode, NULL, NULL, NULL, 0, @Gross);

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

/* ------------------------------------------------------------------ 4. cleanup also removes orphaned visitor vendors */
ALTER PROCEDURE [ap].[usp_Cleanup]
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;
    DECLARE @MaxAgeDays INT = COALESCE(TRY_CAST((SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = N'Ap.Cleanup.MaxAgeDays') AS INT), 30);
    DECLARE @KeepNewest INT = COALESCE(TRY_CAST((SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = N'Ap.Cleanup.KeepNewest') AS INT), 300);

    BEGIN TRY
        BEGIN TRANSACTION;
        CREATE TABLE #doomed (InvoiceId INT NOT NULL PRIMARY KEY, VendorId INT NOT NULL);
        INSERT INTO #doomed (InvoiceId, VendorId)
        SELECT InvoiceId, VendorId
        FROM (SELECT InvoiceId, VendorId, CreatedAtUtc, ROW_NUMBER() OVER (ORDER BY CreatedAtUtc DESC, InvoiceId DESC) AS Rn
              FROM [ap].[Invoice] WHERE [Source] <> N'Seed') v
        WHERE CreatedAtUtc < DATEADD(DAY, -@MaxAgeDays, SYSUTCDATETIME()) OR Rn > @KeepNewest;

        EXEC [ap].[usp_GuardOpen];   -- visitor invoices of any status may be deleted from here
        DELETE jl FROM [ap].[JournalLine] jl JOIN [ap].[JournalEntry] je ON je.JournalEntryId = jl.JournalEntryId JOIN #doomed d ON d.InvoiceId = je.InvoiceId;
        DELETE je FROM [ap].[JournalEntry] je JOIN #doomed d ON d.InvoiceId = je.InvoiceId;
        DELETE l FROM [ap].[InvoiceLine] l JOIN #doomed d ON d.InvoiceId = l.InvoiceId;
        DELETE i FROM [ap].[Invoice] i JOIN #doomed d ON d.InvoiceId = i.InvoiceId;
        EXEC [ap].[usp_GuardClose];
        DECLARE @Deleted INT = (SELECT COUNT(*) FROM #doomed);
        -- Only vendors of the invoices just deleted, only visitor vendors, only when no invoice of any kind is left.
        DELETE v FROM [ap].[Vendor] v
        WHERE v.IsSeed = 0 AND v.VendorId IN (SELECT VendorId FROM #doomed)
          AND NOT EXISTS (SELECT 1 FROM [ap].[Invoice] i WHERE i.VendorId = v.VendorId);
        DECLARE @VendorsDeleted INT = @@ROWCOUNT;
        COMMIT TRANSACTION;
        SELECT @Deleted AS InvoicesDeleted, @VendorsDeleted AS VendorsDeleted;
    END TRY
    BEGIN CATCH
        IF XACT_STATE() <> 0 ROLLBACK TRANSACTION;
        THROW;
    END CATCH
END
GO

/* ------------------------------------------------------------------ 5. the app creates a vendor only through a procedure */
-- No INSERT right on ap.Vendor (it would also allow IsSeed = 1, and a trigger to stop that would break OUTPUT INSERTED for every caller).
-- The procedure returns the vendor with that normalised name, or creates a visitor vendor (IsSeed = 0).
CREATE PROCEDURE [ap].[usp_EnsureVendor]
    @VendorName         NVARCHAR(100),
    @NormalizedName     NVARCHAR(100),
    @Country            NVARCHAR(40),
    @Currency           NCHAR(3),
    @DefaultAccountCode NVARCHAR(6) = NULL
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @Id INT = (SELECT VendorId FROM [ap].[Vendor] WHERE NormalizedName = @NormalizedName);
    IF @Id IS NULL
    BEGIN
        BEGIN TRY
            INSERT INTO [ap].[Vendor] (VendorName, NormalizedName, Country, Currency, DefaultAccountCode, IsSeed)
            VALUES (@VendorName, @NormalizedName, @Country, @Currency, @DefaultAccountCode, 0);
            SET @Id = SCOPE_IDENTITY();
        END TRY
        BEGIN CATCH
            IF ERROR_NUMBER() NOT IN (2601, 2627) THROW;   -- two uploads of one new vendor at the same moment: take the other's row
            SET @Id = (SELECT VendorId FROM [ap].[Vendor] WHERE NormalizedName = @NormalizedName);
        END CATCH
    END
    SELECT @Id AS VendorId;
END
GO
GRANT EXECUTE ON [ap].[usp_EnsureVendor] TO [role_invoices];
GO

/* ------------------------------------------------------------------ 6 and 7. views: columns are only added */
ALTER VIEW [rpt].[ApVendor] AS
SELECT v.VendorId AS VendorKey, v.VendorName, v.Country, v.Currency, a.AccountKey AS DefaultAccountKey, v.IsSeed,
       CAST(CASE WHEN v.IsSeed = 1 THEN v.VendorName ELSE N'Visitor upload' END AS NVARCHAR(100)) AS VendorNameShown
FROM [ap].[Vendor] v
LEFT JOIN [demo].[Account] a ON a.AccountCode = v.DefaultAccountCode;
GO

ALTER VIEW [rpt].[ApInvoice] AS
SELECT i.InvoiceId AS InvoiceKey, i.InvoiceNumber, i.VendorId AS VendorKey, i.InvoiceDate, i.PostingDateKey, i.DueDate,
       i.Currency, i.NetAmountLcy, i.TaxAmountLcy, i.GrossAmountLcy, i.FxRate, i.GrossAmount, i.[Status], i.[Source],
       i.ExtractionConfidence, i.ProcessingSeconds, i.AiCostUsd, i.CreatedAtUtc, i.PostedAtUtc,
       CAST(CASE WHEN i.[Source] = N'Upload' THEN N'Visitor upload' ELSE v.VendorName END AS NVARCHAR(100)) AS VendorNameShown,
       CAST(CASE WHEN i.[Source] = N'Upload' THEN N'... ' + RIGHT(i.InvoiceNumber, 4) ELSE i.InvoiceNumber END AS NVARCHAR(64)) AS InvoiceNumberShown,
       i.DocType, i.PaidBy, i.VatTreatment
FROM [ap].[Invoice] i
JOIN [ap].[Vendor] v ON v.VendorId = i.VendorId
WHERE i.[Status] <> N'Draft';
GO

ALTER VIEW [rpt].[ApInvoiceLine] AS
SELECT l.InvoiceId AS InvoiceKey, l.LineNumber, l.[Description], l.Quantity, l.UnitPriceLcy, l.NetAmount, l.TaxRate,
       l.AccountKey, l.DepartmentKey, l.RegionKey, l.CodingConfidence, l.CodingReason, l.CodingChangedByUser,
       CAST(CASE WHEN i.[Source] = N'Upload' THEN N'(hidden)' ELSE l.[Description] END AS NVARCHAR(200)) AS DescriptionShown,
       CAST(CASE WHEN i.[Source] = N'Upload' THEN N'(hidden)' ELSE l.CodingReason END AS NVARCHAR(400)) AS CodingReasonShown
FROM [ap].[InvoiceLine] l
JOIN [ap].[Invoice] i ON i.InvoiceId = l.InvoiceId AND i.[Status] <> N'Draft';
GO

ALTER VIEW [rpt].[OpenInvoices] AS
SELECT i.InvoiceId AS InvoiceKey, i.InvoiceNumber, i.VendorId AS VendorKey, v.VendorName, i.InvoiceDate, i.DueDate,
       i.Currency, i.GrossAmountLcy, i.GrossAmount, i.PostingDateKey, i.PostedAtUtc,
       CAST(CASE WHEN i.[Source] = N'Upload' THEN N'Visitor upload' ELSE v.VendorName END AS NVARCHAR(100)) AS VendorNameShown,
       CAST(CASE WHEN i.[Source] = N'Upload' THEN N'... ' + RIGHT(i.InvoiceNumber, 4) ELSE i.InvoiceNumber END AS NVARCHAR(64)) AS InvoiceNumberShown
FROM [ap].[Invoice] i
JOIN [ap].[Vendor] v ON v.VendorId = i.VendorId
WHERE i.[Status] = N'Posted' AND i.MatchedAtUtc IS NULL AND i.DocType <> N'Receipt';
GO
