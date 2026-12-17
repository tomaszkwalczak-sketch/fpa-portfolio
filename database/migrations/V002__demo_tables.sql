-- V002: the demo schema (SYNTHETIC DATA, fictional company Northwind Cloud Software, EUR).
-- Part 1: the same tables and columns as legacy/01_create_demo_schema.sql (no USE, no DROP block).
-- Part 2: derived history tables (Capex, WorkingCapital, Pipeline, PipelineDeal, FxRate).
-- The as-of month lives in demo.SyntheticDataNotice.ActualsThrough; nothing else stores it.

/* ---------------------------- dimensions ---------------------------- */
CREATE TABLE [demo].[Date] (
    DateKey          INT          NOT NULL CONSTRAINT PK_demo_Date PRIMARY KEY,   -- yyyymmdd
    [Date]           DATE         NOT NULL,
    [Year]           INT          NOT NULL,
    Quarter          NVARCHAR(2)  NOT NULL,
    YearQuarter      NVARCHAR(10) NOT NULL,
    YearQuarterSort  INT          NOT NULL,
    MonthNumber      INT          NOT NULL,
    MonthName        NVARCHAR(10) NOT NULL,
    MonthShort       NVARCHAR(3)  NOT NULL,
    YearMonth        NVARCHAR(8)  NOT NULL,
    YearMonthSort    INT          NOT NULL,
    DayOfMonth       INT          NOT NULL,
    IsMonthEnd       BIT          NOT NULL,
    PeriodType       NVARCHAR(8)  NOT NULL                                      -- Actual / Forecast
);
GO

CREATE TABLE [demo].[Scenario] (
    ScenarioKey  INT          NOT NULL CONSTRAINT PK_demo_Scenario PRIMARY KEY,
    Scenario     NVARCHAR(30) NOT NULL,
    ScenarioType NVARCHAR(10) NOT NULL,     -- Actual / Budget / Forecast
    ScenarioCase NVARCHAR(10) NOT NULL,     -- Actual / Budget / Base / Upside / Downside
    SortOrder    INT          NOT NULL
);
GO

CREATE TABLE [demo].[Department] (
    DepartmentKey INT          NOT NULL CONSTRAINT PK_demo_Department PRIMARY KEY,
    Department    NVARCHAR(40) NOT NULL,
    CostFunction  NVARCHAR(40) NOT NULL,
    SortOrder     INT          NOT NULL
);
GO

CREATE TABLE [demo].[Account] (
    AccountKey       INT          NOT NULL CONSTRAINT PK_demo_Account PRIMARY KEY,
    AccountCode      NVARCHAR(6)  NOT NULL,
    Account          NVARCHAR(40) NOT NULL,
    AccountGroup     NVARCHAR(40) NOT NULL,
    AccountGroupSort INT          NOT NULL,
    CostType         NVARCHAR(12) NOT NULL,   -- Revenue / Payroll / Non-Payroll
    DepartmentKey    INT          NOT NULL CONSTRAINT FK_demo_Account_Department REFERENCES [demo].[Department] (DepartmentKey),
    IsRevenue        BIT          NOT NULL
);
GO

CREATE TABLE [demo].[Region] (
    RegionKey INT          NOT NULL CONSTRAINT PK_demo_Region PRIMARY KEY,
    Region    NVARCHAR(30) NOT NULL,
    SortOrder INT          NOT NULL
);
GO

CREATE TABLE [demo].[Product] (
    ProductKey    INT          NOT NULL CONSTRAINT PK_demo_Product PRIMARY KEY,
    Product       NVARCHAR(40) NOT NULL,
    ProductFamily NVARCHAR(20) NOT NULL,
    SortOrder     INT          NOT NULL
);
GO

CREATE TABLE [demo].[CustomerSegment] (
    SegmentKey      INT          NOT NULL CONSTRAINT PK_demo_CustomerSegment PRIMARY KEY,
    CustomerSegment NVARCHAR(30) NOT NULL,
    SortOrder       INT          NOT NULL
);
GO

CREATE TABLE [demo].[ProfitAndLossLine] (
    LineKey           INT          NOT NULL CONSTRAINT PK_demo_PLLine PRIMARY KEY,
    LineCode          NVARCHAR(10) NOT NULL,
    ProfitAndLossLine NVARCHAR(40) NOT NULL,
    LineType          NVARCHAR(10) NOT NULL,   -- Amount / Percent
    SortOrder         INT          NOT NULL,
    IndentLevel       INT          NOT NULL,
    IsSubtotal        BIT          NOT NULL
);
GO

CREATE TABLE [demo].[SyntheticDataNotice] (
    NoticeKey      INT           NOT NULL CONSTRAINT PK_demo_Notice PRIMARY KEY,
    Notice         NVARCHAR(400) NOT NULL,
    Company        NVARCHAR(60)  NOT NULL,
    GeneratedBy    NVARCHAR(60)  NOT NULL,
    RandomSeed     INT           NOT NULL,
    ActualsThrough DATE          NOT NULL    -- the as-of month-end: the single place where it is stored
);
GO

/* ------------------------------ facts ------------------------------- */
-- Grain: month-end x scenario x account x department x region x product x segment
CREATE TABLE [demo].[Financials] (
    DateKey       INT           NOT NULL CONSTRAINT FK_demo_Fin_Date REFERENCES [demo].[Date] (DateKey),
    ScenarioKey   INT           NOT NULL CONSTRAINT FK_demo_Fin_Scenario REFERENCES [demo].[Scenario] (ScenarioKey),
    AccountKey    INT           NOT NULL CONSTRAINT FK_demo_Fin_Account REFERENCES [demo].[Account] (AccountKey),
    DepartmentKey INT           NOT NULL CONSTRAINT FK_demo_Fin_Department REFERENCES [demo].[Department] (DepartmentKey),
    RegionKey     INT           NOT NULL CONSTRAINT FK_demo_Fin_Region REFERENCES [demo].[Region] (RegionKey),
    ProductKey    INT           NOT NULL CONSTRAINT FK_demo_Fin_Product REFERENCES [demo].[Product] (ProductKey),
    SegmentKey    INT           NOT NULL CONSTRAINT FK_demo_Fin_Segment REFERENCES [demo].[CustomerSegment] (SegmentKey),
    Amount        DECIMAL(18,2) NOT NULL,   -- EUR, revenue and costs both stored as positive amounts
    CONSTRAINT PK_demo_Financials PRIMARY KEY (DateKey, ScenarioKey, AccountKey, RegionKey, ProductKey, SegmentKey)
);
GO

-- Grain: month-end x scenario x region x product x segment (ARR bridge + customer counts)
CREATE TABLE [demo].[RecurringRevenue] (
    DateKey          INT           NOT NULL CONSTRAINT FK_demo_Arr_Date REFERENCES [demo].[Date] (DateKey),
    ScenarioKey      INT           NOT NULL CONSTRAINT FK_demo_Arr_Scenario REFERENCES [demo].[Scenario] (ScenarioKey),
    RegionKey        INT           NOT NULL CONSTRAINT FK_demo_Arr_Region REFERENCES [demo].[Region] (RegionKey),
    ProductKey       INT           NOT NULL CONSTRAINT FK_demo_Arr_Product REFERENCES [demo].[Product] (ProductKey),
    SegmentKey       INT           NOT NULL CONSTRAINT FK_demo_Arr_Segment REFERENCES [demo].[CustomerSegment] (SegmentKey),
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
    CONSTRAINT PK_demo_RecurringRevenue PRIMARY KEY (DateKey, ScenarioKey, RegionKey, ProductKey, SegmentKey)
);
GO

-- Grain: month-end x scenario x department
CREATE TABLE [demo].[Headcount] (
    DateKey       INT NOT NULL CONSTRAINT FK_demo_Hc_Date REFERENCES [demo].[Date] (DateKey),
    ScenarioKey   INT NOT NULL CONSTRAINT FK_demo_Hc_Scenario REFERENCES [demo].[Scenario] (ScenarioKey),
    DepartmentKey INT NOT NULL CONSTRAINT FK_demo_Hc_Department REFERENCES [demo].[Department] (DepartmentKey),
    Headcount     INT NOT NULL,
    CONSTRAINT PK_demo_Headcount PRIMARY KEY (DateKey, ScenarioKey, DepartmentKey)
);
GO

-- Grain: month-end x scenario (company level cash roll-forward)
CREATE TABLE [demo].[CashFlow] (
    DateKey                INT           NOT NULL CONSTRAINT FK_demo_Cash_Date REFERENCES [demo].[Date] (DateKey),
    ScenarioKey            INT           NOT NULL CONSTRAINT FK_demo_Cash_Scenario REFERENCES [demo].[Scenario] (ScenarioKey),
    OpeningCash            DECIMAL(18,2) NOT NULL,
    EBITDA                 DECIMAL(18,2) NOT NULL,
    CashTaxes              DECIMAL(18,2) NOT NULL,   -- negative = outflow
    InterestIncome         DECIMAL(18,2) NOT NULL,
    ChangeInWorkingCapital DECIMAL(18,2) NOT NULL,   -- positive = cash inflow (deferred revenue build)
    OperatingCashFlow      DECIMAL(18,2) NOT NULL,
    CapitalExpenditure     DECIMAL(18,2) NOT NULL,   -- positive outflow amount
    FreeCashFlow           DECIMAL(18,2) NOT NULL,
    ClosingCash            DECIMAL(18,2) NOT NULL,
    CONSTRAINT PK_demo_CashFlow PRIMARY KEY (DateKey, ScenarioKey)
);
GO

/* ---------------- derived history (actual months unless stated) ---------------- */
-- Capex split of CashFlow.CapitalExpenditure. The three categories sum to it exactly, per month.
CREATE TABLE [demo].[Capex] (
    DateKey       INT           NOT NULL CONSTRAINT FK_demo_Capex_Date REFERENCES [demo].[Date] (DateKey),
    ScenarioKey   INT           NOT NULL CONSTRAINT FK_demo_Capex_Scenario REFERENCES [demo].[Scenario] (ScenarioKey),
    CapexCategory NVARCHAR(30)  NOT NULL CONSTRAINT CK_demo_Capex_Category
                  CHECK (CapexCategory IN (N'Maintenance', N'New-hire equipment', N'Projects')),
    Amount        DECIMAL(18,2) NOT NULL,   -- positive outflow
    CONSTRAINT PK_demo_Capex PRIMARY KEY (DateKey, ScenarioKey, CapexCategory)
);
GO

-- Working capital balances and flows. Change in deferred revenue - change in receivables + change in payables
-- + OtherWorkingCapital = CashFlow.ChangeInWorkingCapital, to the cent. OtherWorkingCapital is the visible
-- balancing line between the stated billing, collection and payment rules and the legacy cash flow.
CREATE TABLE [demo].[WorkingCapital] (
    DateKey                    INT           NOT NULL CONSTRAINT FK_demo_Wc_Date REFERENCES [demo].[Date] (DateKey),
    ScenarioKey                INT           NOT NULL CONSTRAINT FK_demo_Wc_Scenario REFERENCES [demo].[Scenario] (ScenarioKey),
    Billings                   DECIMAL(18,2) NOT NULL,
    CashCollected              DECIMAL(18,2) NOT NULL,
    AccountsReceivable         DECIMAL(18,2) NOT NULL,   -- closing balance
    DeferredRevenue            DECIMAL(18,2) NOT NULL,   -- closing balance
    SupplierSpend              DECIMAL(18,2) NOT NULL,
    SupplierPayments           DECIMAL(18,2) NOT NULL,
    AccountsPayable            DECIMAL(18,2) NOT NULL,   -- closing balance
    OtherWorkingCapital        DECIMAL(18,2) NOT NULL,   -- balancing line (cash effect, positive = inflow)
    OpeningAccountsReceivable  DECIMAL(18,2) NOT NULL,
    OpeningDeferredRevenue     DECIMAL(18,2) NOT NULL,
    OpeningAccountsPayable     DECIMAL(18,2) NOT NULL,
    CONSTRAINT PK_demo_WorkingCapital PRIMARY KEY (DateKey, ScenarioKey)
);
GO

-- Pipeline history by region (actual months). WonARR = actual NewBusinessARR of the region.
CREATE TABLE [demo].[Pipeline] (
    DateKey             INT           NOT NULL CONSTRAINT FK_demo_Pipe_Date REFERENCES [demo].[Date] (DateKey),
    RegionKey           INT           NOT NULL CONSTRAINT FK_demo_Pipe_Region REFERENCES [demo].[Region] (RegionKey),
    PipelineCreatedARR  DECIMAL(18,2) NOT NULL,
    WonARR              DECIMAL(18,2) NOT NULL,
    LostARR             DECIMAL(18,2) NOT NULL,
    AvgSalesCycleMonths DECIMAL(4,1)  NOT NULL,
    CONSTRAINT PK_demo_Pipeline PRIMARY KEY (DateKey, RegionKey)
);
GO

-- Named OPEN deals (fictional customers) that expect to close after the as-of month.
CREATE TABLE [demo].[PipelineDeal] (
    DealKey              INT           NOT NULL CONSTRAINT PK_demo_PipelineDeal PRIMARY KEY,
    DealName             NVARCHAR(80)  NOT NULL,
    RegionKey            INT           NOT NULL CONSTRAINT FK_demo_Deal_Region REFERENCES [demo].[Region] (RegionKey),
    ProductKey           INT           NOT NULL CONSTRAINT FK_demo_Deal_Product REFERENCES [demo].[Product] (ProductKey),
    SegmentKey           INT           NOT NULL CONSTRAINT FK_demo_Deal_Segment REFERENCES [demo].[CustomerSegment] (SegmentKey),
    CreatedDateKey       INT           NOT NULL CONSTRAINT FK_demo_Deal_Created REFERENCES [demo].[Date] (DateKey),
    ExpectedCloseDateKey INT           NOT NULL CONSTRAINT FK_demo_Deal_Close REFERENCES [demo].[Date] (DateKey),
    Stage                NVARCHAR(20)  NOT NULL CONSTRAINT CK_demo_Deal_Stage
                         CHECK (Stage IN (N'Qualify', N'Discovery', N'Proposal', N'Negotiation')),
    Probability          DECIMAL(5,4)  NOT NULL CONSTRAINT CK_demo_Deal_Prob CHECK (Probability > 0 AND Probability < 1),
    ARR                  DECIMAL(18,2) NOT NULL CONSTRAINT CK_demo_Deal_Arr CHECK (ARR > 0),
    CONSTRAINT CK_demo_Deal_Dates CHECK (ExpectedCloseDateKey > CreatedDateKey)
);
GO

-- EUR/USD month-end rate for every month of the Date table (actual and planning months).
CREATE TABLE [demo].[FxRate] (
    DateKey    INT          NOT NULL CONSTRAINT FK_demo_Fx_Date REFERENCES [demo].[Date] (DateKey),
    Currency   NCHAR(3)     NOT NULL,
    RateToEur  DECIMAL(9,6) NOT NULL,   -- 1 EUR = RateToEur units of Currency (EUR/USD)
    CONSTRAINT PK_demo_FxRate PRIMARY KEY (DateKey, Currency)
);
GO
