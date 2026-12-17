-- V004: the ap schema (invoice app). See docs/DATA_CONTRACT.md section 3.4.
-- Journal tables are written only by the ap procedures (V007).

CREATE TABLE [ap].[Vendor] (
    VendorId           INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_ap_Vendor PRIMARY KEY,
    VendorName         NVARCHAR(100) NOT NULL,
    NormalizedName     NVARCHAR(100) NOT NULL,
    Country            NVARCHAR(40)  NOT NULL,
    Currency           NCHAR(3)      NOT NULL,
    DefaultAccountCode NVARCHAR(6)   NULL,
    IsSeed             BIT           NOT NULL CONSTRAINT DF_ap_Vendor_IsSeed DEFAULT 0,
    CONSTRAINT UQ_ap_Vendor_Normalized UNIQUE (NormalizedName),
    CONSTRAINT CK_ap_Vendor_Currency CHECK (Currency IN (N'EUR', N'USD', N'GBP'))
);
GO

CREATE TABLE [ap].[BalanceSheetAccount] (
    LedgerAccountCode NVARCHAR(6)  NOT NULL CONSTRAINT PK_ap_BalanceSheetAccount PRIMARY KEY,
    LedgerAccountName NVARCHAR(60) NOT NULL
);
GO
INSERT INTO [ap].[BalanceSheetAccount] (LedgerAccountCode, LedgerAccountName)
VALUES (N'1010', N'Bank'), (N'1420', N'Input VAT'), (N'2010', N'Accounts Payable');
GO

CREATE TABLE [ap].[Invoice] (
    InvoiceId            INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_ap_Invoice PRIMARY KEY,
    InvoiceNumber        NVARCHAR(60)  NOT NULL,
    VendorId             INT           NOT NULL CONSTRAINT FK_ap_Invoice_Vendor REFERENCES [ap].[Vendor] (VendorId),
    InvoiceDate          DATE          NOT NULL,   -- the original date on the document (may be before the as-of month)
    PostingDateKey       INT           NULL CONSTRAINT FK_ap_Invoice_PostingDate REFERENCES [demo].[Date] (DateKey),
    DueDate              DATE          NULL,
    Currency             NCHAR(3)      NOT NULL,
    NetAmountLcy         DECIMAL(18,2) NOT NULL,
    TaxAmountLcy         DECIMAL(18,2) NOT NULL,
    GrossAmountLcy       DECIMAL(18,2) NOT NULL,
    FxRate               DECIMAL(9,6)  NOT NULL,   -- units of Currency per 1 EUR (demo.FxRate.RateToEur); EUR = 1
    GrossAmount          DECIMAL(18,2) NOT NULL,   -- EUR
    [Status]             NVARCHAR(10)  NOT NULL CONSTRAINT DF_ap_Invoice_Status DEFAULT N'Draft',
    [Source]             NVARCHAR(10)  NOT NULL,
    ExtractionConfidence DECIMAL(5,4)  NULL,
    ProcessingSeconds    DECIMAL(8,2)  NULL,
    AiCostUsd            DECIMAL(10,6) NULL,
    CreatedAtUtc         DATETIME2(0)  NOT NULL CONSTRAINT DF_ap_Invoice_Created DEFAULT SYSUTCDATETIME(),
    PostedAtUtc          DATETIME2(0)  NULL,
    SessionId            UNIQUEIDENTIFIER NULL,
    FileBlobPath         NVARCHAR(400) NULL,
    ExtractionJson       NVARCHAR(MAX) NULL,
    ExpiresAtUtc         DATETIME2(0)  NULL,
    MatchedAtUtc         DATETIME2(0)  NULL,       -- added: set when the invoice is matched to a bank line (Excel workbook)
    CONSTRAINT CK_ap_Invoice_Currency CHECK (Currency IN (N'EUR', N'USD', N'GBP')),
    CONSTRAINT CK_ap_Invoice_Status CHECK ([Status] IN (N'Draft', N'Posted', N'Reversed')),
    CONSTRAINT CK_ap_Invoice_Source CHECK ([Source] IN (N'Upload', N'Generated', N'Seed')),
    CONSTRAINT CK_ap_Invoice_Fx CHECK (FxRate > 0 AND (Currency <> N'EUR' OR FxRate = 1)),
    CONSTRAINT CK_ap_Invoice_Gross CHECK (GrossAmountLcy = NetAmountLcy + TaxAmountLcy),
    CONSTRAINT CK_ap_Invoice_GrossEur CHECK (ABS(GrossAmount - GrossAmountLcy / FxRate) <= 0.01),
    CONSTRAINT CK_ap_Invoice_Json CHECK (ExtractionJson IS NULL OR ISJSON(ExtractionJson) = 1),
    CONSTRAINT CK_ap_Invoice_Confidence CHECK (ExtractionConfidence IS NULL OR ExtractionConfidence BETWEEN 0 AND 1),
    CONSTRAINT CK_ap_Invoice_Posted CHECK ([Status] = N'Draft' OR (PostingDateKey IS NOT NULL AND PostedAtUtc IS NOT NULL))
);
GO
CREATE INDEX IX_ap_Invoice_Vendor ON [ap].[Invoice] (VendorId);
CREATE INDEX IX_ap_Invoice_Status ON [ap].[Invoice] ([Status], PostingDateKey);
CREATE INDEX IX_ap_Invoice_Session ON [ap].[Invoice] (SessionId, CreatedAtUtc);
GO

CREATE TABLE [ap].[InvoiceLine] (
    InvoiceId          INT           NOT NULL CONSTRAINT FK_ap_InvoiceLine_Invoice REFERENCES [ap].[Invoice] (InvoiceId),
    LineNumber         INT           NOT NULL,
    [Description]      NVARCHAR(200) NOT NULL,
    Quantity           DECIMAL(18,4) NOT NULL,
    UnitPriceLcy       DECIMAL(18,4) NOT NULL,
    NetAmount          DECIMAL(18,2) NOT NULL,   -- EUR
    TaxRate            DECIMAL(5,4)  NOT NULL,
    AccountKey         INT           NOT NULL CONSTRAINT FK_ap_InvoiceLine_Account REFERENCES [demo].[Account] (AccountKey),
    DepartmentKey      INT           NOT NULL CONSTRAINT FK_ap_InvoiceLine_Department REFERENCES [demo].[Department] (DepartmentKey),
    RegionKey          INT           NOT NULL CONSTRAINT FK_ap_InvoiceLine_Region REFERENCES [demo].[Region] (RegionKey),
    CodingConfidence   DECIMAL(5,4)  NULL,
    CodingReason       NVARCHAR(400) NULL,
    CodingChangedByUser BIT          NOT NULL CONSTRAINT DF_ap_InvoiceLine_Changed DEFAULT 0,
    AiAccountCode      NVARCHAR(6)   NULL,       -- the AI's original proposal, kept for accuracy KPIs
    CONSTRAINT PK_ap_InvoiceLine PRIMARY KEY (InvoiceId, LineNumber),
    CONSTRAINT CK_ap_InvoiceLine_Confidence CHECK (CodingConfidence IS NULL OR CodingConfidence BETWEEN 0 AND 1)
);
GO
CREATE INDEX IX_ap_InvoiceLine_Account ON [ap].[InvoiceLine] (AccountKey);
GO

CREATE TABLE [ap].[JournalEntry] (
    JournalEntryId INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_ap_JournalEntry PRIMARY KEY,
    InvoiceId      INT           NOT NULL CONSTRAINT FK_ap_JournalEntry_Invoice REFERENCES [ap].[Invoice] (InvoiceId),
    PostingDateKey INT           NOT NULL CONSTRAINT FK_ap_JournalEntry_Date REFERENCES [demo].[Date] (DateKey),
    EntryType      NVARCHAR(10)  NOT NULL,
    Reason         NVARCHAR(200) NULL,
    PostedAtUtc    DATETIME2(0)  NOT NULL CONSTRAINT DF_ap_JournalEntry_Posted DEFAULT SYSUTCDATETIME(),
    CONSTRAINT CK_ap_JournalEntry_Type CHECK (EntryType IN (N'Post', N'Reversal'))
);
GO
CREATE INDEX IX_ap_JournalEntry_Invoice ON [ap].[JournalEntry] (InvoiceId);
GO

CREATE TABLE [ap].[JournalLine] (
    JournalEntryId    INT           NOT NULL CONSTRAINT FK_ap_JournalLine_Entry REFERENCES [ap].[JournalEntry] (JournalEntryId),
    LineNumber        INT           NOT NULL,
    LedgerAccountCode NVARCHAR(6)   NOT NULL,
    AccountKey        INT           NULL CONSTRAINT FK_ap_JournalLine_Account REFERENCES [demo].[Account] (AccountKey),   -- NULL for balance-sheet lines
    DepartmentKey     INT           NULL CONSTRAINT FK_ap_JournalLine_Department REFERENCES [demo].[Department] (DepartmentKey),
    RegionKey         INT           NULL CONSTRAINT FK_ap_JournalLine_Region REFERENCES [demo].[Region] (RegionKey),
    Debit             DECIMAL(18,2) NOT NULL,
    Credit            DECIMAL(18,2) NOT NULL,
    CONSTRAINT PK_ap_JournalLine PRIMARY KEY (JournalEntryId, LineNumber),
    CONSTRAINT CK_ap_JournalLine_Amounts CHECK (Debit >= 0 AND Credit >= 0 AND (Debit = 0 OR Credit = 0))
);
GO
