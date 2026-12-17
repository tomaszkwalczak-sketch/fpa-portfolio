-- V003: the plan schema (Forecast Studio). See docs/DATA_CONTRACT.md section 3.3.
-- Names are bracketed: [plan] is a reserved word in newer SQL Server versions.

CREATE TABLE [plan].[ForecastVersion] (
    VersionId       INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_plan_ForecastVersion PRIMARY KEY,
    -- The key under which the version appears in rpt.Scenario. Demo scenarios use keys 1-5, so versions can never collide.
    ScenarioKey     AS (1000 + VersionId) PERSISTED NOT NULL,
    VersionName     NVARCHAR(30)  NOT NULL,   -- shown as rpt.Scenario.Scenario (NVARCHAR(30) there)
    AsOfDate        DATE          NOT NULL,
    [Status]        NVARCHAR(10)  NOT NULL,
    ForecastCase    NVARCHAR(10)  NOT NULL,
    SessionId       UNIQUEIDENTIFIER NULL,    -- NULL for official versions (made by jobs)
    IsOfficial      BIT           NOT NULL CONSTRAINT DF_plan_ForecastVersion_IsOfficial DEFAULT 0,
    IsSeed          BIT           NOT NULL CONSTRAINT DF_plan_ForecastVersion_IsSeed DEFAULT 0,
    ParentVersionId INT           NULL CONSTRAINT FK_plan_ForecastVersion_Parent REFERENCES [plan].[ForecastVersion] (VersionId),
    Comment         NVARCHAR(200) NULL,
    CreatedAtUtc    DATETIME2(0)  NOT NULL CONSTRAINT DF_plan_ForecastVersion_Created DEFAULT SYSUTCDATETIME(),
    UpdatedAtUtc    DATETIME2(0)  NOT NULL CONSTRAINT DF_plan_ForecastVersion_Updated DEFAULT SYSUTCDATETIME(),
    PublishedAtUtc  DATETIME2(0)  NULL,
    PublishedBy     NVARCHAR(40)  NULL,
    EngineVersion   NVARCHAR(20)  NULL,
    CONSTRAINT CK_plan_ForecastVersion_Id CHECK (VersionId >= 1),
    CONSTRAINT CK_plan_ForecastVersion_ScenarioKey CHECK (ScenarioKey > 5),
    CONSTRAINT CK_plan_ForecastVersion_Name CHECK (LEN(VersionName) >= 1),
    CONSTRAINT CK_plan_ForecastVersion_Status CHECK ([Status] IN (N'Draft', N'Submitted', N'Approved', N'Published', N'Archived')),
    CONSTRAINT CK_plan_ForecastVersion_Case CHECK (ForecastCase IN (N'Base', N'Upside', N'Downside', N'Custom')),
    CONSTRAINT CK_plan_ForecastVersion_Official CHECK (IsOfficial = 0 OR SessionId IS NULL)
);
GO
CREATE INDEX IX_plan_ForecastVersion_Status ON [plan].[ForecastVersion] ([Status], PublishedAtUtc);
CREATE INDEX IX_plan_ForecastVersion_Session ON [plan].[ForecastVersion] (SessionId, PublishedAtUtc);
GO

CREATE TABLE [plan].[DriverSet] (
    VersionId    INT           NOT NULL CONSTRAINT FK_plan_DriverSet_Version REFERENCES [plan].[ForecastVersion] (VersionId),
    ScenarioId   NVARCHAR(20)  NOT NULL,     -- base, up, down, ai1 ...
    ScenarioName NVARCHAR(60)  NOT NULL,
    DriversJson  NVARCHAR(MAX) NOT NULL,
    UpdatedAtUtc DATETIME2(0)  NOT NULL CONSTRAINT DF_plan_DriverSet_Updated DEFAULT SYSUTCDATETIME(),
    CONSTRAINT PK_plan_DriverSet PRIMARY KEY (VersionId, ScenarioId),
    CONSTRAINT CK_plan_DriverSet_Json CHECK (ISJSON(DriversJson) = 1)
);
GO

CREATE TABLE [plan].[Adjustment] (
    AdjustmentId INT IDENTITY(1,1) NOT NULL CONSTRAINT PK_plan_Adjustment PRIMARY KEY,
    VersionId    INT           NOT NULL CONSTRAINT FK_plan_Adjustment_Version REFERENCES [plan].[ForecastVersion] (VersionId),
    ScenarioId   NVARCHAR(20)  NULL,         -- added: adjustments apply per scenario (NULL = every scenario)
    AccountCode  NVARCHAR(6)   NOT NULL,
    Scope        NVARCHAR(40)  NULL,         -- a region or a department label
    MonthsJson   NVARCHAR(MAX) NOT NULL,
    AdjType      NVARCHAR(10)  NOT NULL,
    Unit         NVARCHAR(3)   NOT NULL,
    Amount       DECIMAL(18,2) NOT NULL,
    Spread       NVARCHAR(10)  NOT NULL,
    TargetMonth  DATE          NULL,
    Comment      NVARCHAR(400) NOT NULL,
    [Source]     NVARCHAR(6)   NOT NULL CONSTRAINT DF_plan_Adjustment_Source DEFAULT N'Manual',
    IsActive     BIT           NOT NULL CONSTRAINT DF_plan_Adjustment_Active DEFAULT 1,
    CONSTRAINT CK_plan_Adjustment_Json CHECK (ISJSON(MonthsJson) = 1),
    CONSTRAINT CK_plan_Adjustment_Type CHECK (AdjType IN (N'increase', N'decrease', N'replace', N'shift')),
    CONSTRAINT CK_plan_Adjustment_Unit CHECK (Unit IN (N'eur', N'pct')),
    CONSTRAINT CK_plan_Adjustment_Spread CHECK (Spread IN (N'perMonth', N'total')),
    CONSTRAINT CK_plan_Adjustment_Source CHECK ([Source] IN (N'Manual', N'AI')),
    CONSTRAINT CK_plan_Adjustment_Comment CHECK (LEN(LTRIM(RTRIM(Comment))) >= 1)   -- a comment is required
);
GO
CREATE INDEX IX_plan_Adjustment_Version ON [plan].[Adjustment] (VersionId);
GO

CREATE TABLE [plan].[Acknowledgement] (
    VersionId    INT           NOT NULL CONSTRAINT FK_plan_Ack_Version REFERENCES [plan].[ForecastVersion] (VersionId),
    NoteId       NVARCHAR(40)  NOT NULL,
    NoteText     NVARCHAR(400) NOT NULL,
    Comment      NVARCHAR(400) NULL,
    CreatedAtUtc DATETIME2(0)  NOT NULL CONSTRAINT DF_plan_Ack_Created DEFAULT SYSUTCDATETIME(),
    CONSTRAINT PK_plan_Acknowledgement PRIMARY KEY (VersionId, NoteId)
);
GO

-- Written by the nightly baseline job.
CREATE TABLE [plan].[ModelRun] (
    RunId        BIGINT IDENTITY(1,1) NOT NULL CONSTRAINT PK_plan_ModelRun PRIMARY KEY,
    AsOfDate     DATE          NOT NULL,
    SeriesKey    NVARCHAR(60)  NOT NULL,
    Method       NVARCHAR(40)  NOT NULL,
    IsSelected   BIT           NOT NULL,
    WAPE         DECIMAL(18,6) NULL,
    MASE         DECIMAL(18,6) NULL,
    Bias         DECIMAL(18,6) NULL,
    BacktestJson NVARCHAR(MAX) NULL,
    ForecastJson NVARCHAR(MAX) NULL,   -- 12 months plus an 80% band
    FallbackUsed BIT           NOT NULL CONSTRAINT DF_plan_ModelRun_Fallback DEFAULT 0,
    RunAtUtc     DATETIME2(0)  NOT NULL CONSTRAINT DF_plan_ModelRun_RunAt DEFAULT SYSUTCDATETIME(),
    CONSTRAINT CK_plan_ModelRun_Backtest CHECK (BacktestJson IS NULL OR ISJSON(BacktestJson) = 1),
    CONSTRAINT CK_plan_ModelRun_Forecast CHECK (ForecastJson IS NULL OR ISJSON(ForecastJson) = 1)
);
GO
CREATE INDEX IX_plan_ModelRun_AsOf ON [plan].[ModelRun] (AsOfDate, SeriesKey);
GO

CREATE TABLE [plan].[Setting] (
    SettingKey   NVARCHAR(60)  NOT NULL CONSTRAINT PK_plan_Setting PRIMARY KEY,
    SettingValue NVARCHAR(400) NOT NULL,
    Description  NVARCHAR(400) NULL,
    UpdatedAtUtc DATETIME2(0)  NOT NULL CONSTRAINT DF_plan_Setting_Updated DEFAULT SYSUTCDATETIME()
);
GO

/* ---- published facts: the 12 forecast months of a version, at the full grain of rpt views 9-12 ---- */
CREATE TABLE [plan].[PublishedFinancials] (
    VersionId     INT           NOT NULL CONSTRAINT FK_plan_PubFin_Version REFERENCES [plan].[ForecastVersion] (VersionId),
    DateKey       INT           NOT NULL CONSTRAINT FK_plan_PubFin_Date REFERENCES [demo].[Date] (DateKey),
    AccountKey    INT           NOT NULL CONSTRAINT FK_plan_PubFin_Account REFERENCES [demo].[Account] (AccountKey),
    DepartmentKey INT           NOT NULL CONSTRAINT FK_plan_PubFin_Department REFERENCES [demo].[Department] (DepartmentKey),
    RegionKey     INT           NOT NULL CONSTRAINT FK_plan_PubFin_Region REFERENCES [demo].[Region] (RegionKey),
    ProductKey    INT           NOT NULL CONSTRAINT FK_plan_PubFin_Product REFERENCES [demo].[Product] (ProductKey),
    SegmentKey    INT           NOT NULL CONSTRAINT FK_plan_PubFin_Segment REFERENCES [demo].[CustomerSegment] (SegmentKey),
    Amount        DECIMAL(18,2) NOT NULL,
    CONSTRAINT PK_plan_PublishedFinancials PRIMARY KEY (VersionId, DateKey, AccountKey, RegionKey, ProductKey, SegmentKey)
);
GO

CREATE TABLE [plan].[PublishedRecurringRevenue] (
    VersionId        INT           NOT NULL CONSTRAINT FK_plan_PubArr_Version REFERENCES [plan].[ForecastVersion] (VersionId),
    DateKey          INT           NOT NULL CONSTRAINT FK_plan_PubArr_Date REFERENCES [demo].[Date] (DateKey),
    RegionKey        INT           NOT NULL CONSTRAINT FK_plan_PubArr_Region REFERENCES [demo].[Region] (RegionKey),
    ProductKey       INT           NOT NULL CONSTRAINT FK_plan_PubArr_Product REFERENCES [demo].[Product] (ProductKey),
    SegmentKey       INT           NOT NULL CONSTRAINT FK_plan_PubArr_Segment REFERENCES [demo].[CustomerSegment] (SegmentKey),
    OpeningARR       DECIMAL(18,2) NOT NULL,
    NewBusinessARR   DECIMAL(18,2) NOT NULL,
    ExpansionARR     DECIMAL(18,2) NOT NULL,
    ContractionARR   DECIMAL(18,2) NOT NULL,
    ChurnedARR       DECIMAL(18,2) NOT NULL,
    ClosingARR       DECIMAL(18,2) NOT NULL,
    OpeningCustomers INT           NOT NULL,
    NewCustomers     INT           NOT NULL,
    ChurnedCustomers INT           NOT NULL,
    ClosingCustomers INT           NOT NULL,
    CONSTRAINT PK_plan_PublishedRecurringRevenue PRIMARY KEY (VersionId, DateKey, RegionKey, ProductKey, SegmentKey),
    CONSTRAINT CK_plan_PubArr_Bridge CHECK (ClosingARR = OpeningARR + NewBusinessARR + ExpansionARR - ContractionARR - ChurnedARR),
    CONSTRAINT CK_plan_PubArr_Customers CHECK (ClosingCustomers = OpeningCustomers + NewCustomers - ChurnedCustomers)
);
GO

CREATE TABLE [plan].[PublishedHeadcount] (
    VersionId     INT NOT NULL CONSTRAINT FK_plan_PubHc_Version REFERENCES [plan].[ForecastVersion] (VersionId),
    DateKey       INT NOT NULL CONSTRAINT FK_plan_PubHc_Date REFERENCES [demo].[Date] (DateKey),
    DepartmentKey INT NOT NULL CONSTRAINT FK_plan_PubHc_Department REFERENCES [demo].[Department] (DepartmentKey),
    Headcount     INT NOT NULL,
    CONSTRAINT PK_plan_PublishedHeadcount PRIMARY KEY (VersionId, DateKey, DepartmentKey)
);
GO

CREATE TABLE [plan].[PublishedCashFlow] (
    VersionId              INT           NOT NULL CONSTRAINT FK_plan_PubCash_Version REFERENCES [plan].[ForecastVersion] (VersionId),
    DateKey                INT           NOT NULL CONSTRAINT FK_plan_PubCash_Date REFERENCES [demo].[Date] (DateKey),
    OpeningCash            DECIMAL(18,2) NOT NULL,
    EBITDA                 DECIMAL(18,2) NOT NULL,
    CashTaxes              DECIMAL(18,2) NOT NULL,
    InterestIncome         DECIMAL(18,2) NOT NULL,
    ChangeInWorkingCapital DECIMAL(18,2) NOT NULL,
    OperatingCashFlow      DECIMAL(18,2) NOT NULL,
    CapitalExpenditure     DECIMAL(18,2) NOT NULL,
    FreeCashFlow           DECIMAL(18,2) NOT NULL,
    ClosingCash            DECIMAL(18,2) NOT NULL,
    CONSTRAINT PK_plan_PublishedCashFlow PRIMARY KEY (VersionId, DateKey),
    CONSTRAINT CK_plan_PubCash_Ocf CHECK (OperatingCashFlow = EBITDA + CashTaxes + InterestIncome + ChangeInWorkingCapital),
    CONSTRAINT CK_plan_PubCash_Fcf CHECK (FreeCashFlow = OperatingCashFlow - CapitalExpenditure),
    CONSTRAINT CK_plan_PubCash_Close CHECK (ClosingCash = OpeningCash + FreeCashFlow)
);
GO

-- The step values behind forecast value added: what each method said for each month.
CREATE TABLE [plan].[PublishedStepValue] (
    VersionId INT           NOT NULL CONSTRAINT FK_plan_PubStep_Version REFERENCES [plan].[ForecastVersion] (VersionId),
    DateKey   INT           NOT NULL CONSTRAINT FK_plan_PubStep_Date REFERENCES [demo].[Date] (DateKey),
    Metric    NVARCHAR(10)  NOT NULL,
    Step      NVARCHAR(12)  NOT NULL,
    Value     DECIMAL(18,2) NOT NULL,
    CONSTRAINT PK_plan_PublishedStepValue PRIMARY KEY (VersionId, DateKey, Metric, Step),
    CONSTRAINT CK_plan_PubStep_Metric CHECK (Metric IN (N'Revenue', N'EBITDA', N'ARR')),
    CONSTRAINT CK_plan_PubStep_Step CHECK (Step IN (N'Naive', N'Statistical', N'DriversOnly', N'Final'))
);
GO
