/* =====================================================================
   FinanceAnalytics - demo schema (SYNTHETIC DATA)
   Fictional company: Northwind Cloud Software (B2B SaaS, EUR)
   Creates the dimensional model used by the FinancialAnalysis Power BI project.
   Existing dbo objects are NOT touched. Safe to re-run: only demo.* is rebuilt.
   ===================================================================== */
USE FinanceAnalytics;
GO

IF SCHEMA_ID(N'demo') IS NULL EXEC (N'CREATE SCHEMA demo AUTHORIZATION dbo');
GO

-- drop in dependency order (facts first)
DROP TABLE IF EXISTS demo.CashFlow;
DROP TABLE IF EXISTS demo.Headcount;
DROP TABLE IF EXISTS demo.RecurringRevenue;
DROP TABLE IF EXISTS demo.Financials;
DROP TABLE IF EXISTS demo.Account;
DROP TABLE IF EXISTS demo.Department;
DROP TABLE IF EXISTS demo.Region;
DROP TABLE IF EXISTS demo.Product;
DROP TABLE IF EXISTS demo.CustomerSegment;
DROP TABLE IF EXISTS demo.Scenario;
DROP TABLE IF EXISTS demo.[Date];
DROP TABLE IF EXISTS demo.ProfitAndLossLine;
DROP TABLE IF EXISTS demo.SyntheticDataNotice;
GO

/* ---------------------------- dimensions ---------------------------- */
CREATE TABLE demo.[Date] (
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

CREATE TABLE demo.Scenario (
    ScenarioKey  INT          NOT NULL CONSTRAINT PK_demo_Scenario PRIMARY KEY,
    Scenario     NVARCHAR(30) NOT NULL,
    ScenarioType NVARCHAR(10) NOT NULL,     -- Actual / Budget / Forecast
    ScenarioCase NVARCHAR(10) NOT NULL,     -- Actual / Budget / Base / Upside / Downside
    SortOrder    INT          NOT NULL
);

CREATE TABLE demo.Department (
    DepartmentKey INT          NOT NULL CONSTRAINT PK_demo_Department PRIMARY KEY,
    Department    NVARCHAR(40) NOT NULL,
    CostFunction  NVARCHAR(40) NOT NULL,
    SortOrder     INT          NOT NULL
);

CREATE TABLE demo.Account (
    AccountKey       INT          NOT NULL CONSTRAINT PK_demo_Account PRIMARY KEY,
    AccountCode      NVARCHAR(6)  NOT NULL,
    Account          NVARCHAR(40) NOT NULL,
    AccountGroup     NVARCHAR(40) NOT NULL,
    AccountGroupSort INT          NOT NULL,
    CostType         NVARCHAR(12) NOT NULL,   -- Revenue / Payroll / Non-Payroll
    DepartmentKey    INT          NOT NULL CONSTRAINT FK_demo_Account_Department REFERENCES demo.Department (DepartmentKey),
    IsRevenue        BIT          NOT NULL
);

CREATE TABLE demo.Region (
    RegionKey INT          NOT NULL CONSTRAINT PK_demo_Region PRIMARY KEY,
    Region    NVARCHAR(30) NOT NULL,
    SortOrder INT          NOT NULL
);

CREATE TABLE demo.Product (
    ProductKey    INT          NOT NULL CONSTRAINT PK_demo_Product PRIMARY KEY,
    Product       NVARCHAR(40) NOT NULL,
    ProductFamily NVARCHAR(20) NOT NULL,
    SortOrder     INT          NOT NULL
);

CREATE TABLE demo.CustomerSegment (
    SegmentKey      INT          NOT NULL CONSTRAINT PK_demo_CustomerSegment PRIMARY KEY,
    CustomerSegment NVARCHAR(30) NOT NULL,
    SortOrder       INT          NOT NULL
);

CREATE TABLE demo.ProfitAndLossLine (
    LineKey           INT          NOT NULL CONSTRAINT PK_demo_PLLine PRIMARY KEY,
    LineCode          NVARCHAR(10) NOT NULL,
    ProfitAndLossLine NVARCHAR(40) NOT NULL,
    LineType          NVARCHAR(10) NOT NULL,   -- Amount / Percent
    SortOrder         INT          NOT NULL,
    IndentLevel       INT          NOT NULL,
    IsSubtotal        BIT          NOT NULL
);

CREATE TABLE demo.SyntheticDataNotice (
    NoticeKey     INT           NOT NULL CONSTRAINT PK_demo_Notice PRIMARY KEY,
    Notice        NVARCHAR(400) NOT NULL,
    Company       NVARCHAR(60)  NOT NULL,
    GeneratedBy   NVARCHAR(60)  NOT NULL,
    RandomSeed    INT           NOT NULL,
    ActualsThrough DATE         NOT NULL
);

/* ------------------------------ facts ------------------------------- */
-- Grain: month-end x scenario x account x department x region x product x segment
CREATE TABLE demo.Financials (
    DateKey       INT           NOT NULL CONSTRAINT FK_demo_Fin_Date REFERENCES demo.[Date] (DateKey),
    ScenarioKey   INT           NOT NULL CONSTRAINT FK_demo_Fin_Scenario REFERENCES demo.Scenario (ScenarioKey),
    AccountKey    INT           NOT NULL CONSTRAINT FK_demo_Fin_Account REFERENCES demo.Account (AccountKey),
    DepartmentKey INT           NOT NULL CONSTRAINT FK_demo_Fin_Department REFERENCES demo.Department (DepartmentKey),
    RegionKey     INT           NOT NULL CONSTRAINT FK_demo_Fin_Region REFERENCES demo.Region (RegionKey),
    ProductKey    INT           NOT NULL CONSTRAINT FK_demo_Fin_Product REFERENCES demo.Product (ProductKey),
    SegmentKey    INT           NOT NULL CONSTRAINT FK_demo_Fin_Segment REFERENCES demo.CustomerSegment (SegmentKey),
    Amount        DECIMAL(18,2) NOT NULL,   -- EUR, revenue and costs both stored as positive amounts
    CONSTRAINT PK_demo_Financials PRIMARY KEY (DateKey, ScenarioKey, AccountKey, RegionKey, ProductKey, SegmentKey)
);

-- Grain: month-end x scenario x region x product x segment (ARR bridge + customer counts)
CREATE TABLE demo.RecurringRevenue (
    DateKey          INT           NOT NULL CONSTRAINT FK_demo_Arr_Date REFERENCES demo.[Date] (DateKey),
    ScenarioKey      INT           NOT NULL CONSTRAINT FK_demo_Arr_Scenario REFERENCES demo.Scenario (ScenarioKey),
    RegionKey        INT           NOT NULL CONSTRAINT FK_demo_Arr_Region REFERENCES demo.Region (RegionKey),
    ProductKey       INT           NOT NULL CONSTRAINT FK_demo_Arr_Product REFERENCES demo.Product (ProductKey),
    SegmentKey       INT           NOT NULL CONSTRAINT FK_demo_Arr_Segment REFERENCES demo.CustomerSegment (SegmentKey),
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

-- Grain: month-end x scenario x department
CREATE TABLE demo.Headcount (
    DateKey       INT NOT NULL CONSTRAINT FK_demo_Hc_Date REFERENCES demo.[Date] (DateKey),
    ScenarioKey   INT NOT NULL CONSTRAINT FK_demo_Hc_Scenario REFERENCES demo.Scenario (ScenarioKey),
    DepartmentKey INT NOT NULL CONSTRAINT FK_demo_Hc_Department REFERENCES demo.Department (DepartmentKey),
    Headcount     INT NOT NULL,
    CONSTRAINT PK_demo_Headcount PRIMARY KEY (DateKey, ScenarioKey, DepartmentKey)
);

-- Grain: month-end x scenario (company level cash roll-forward)
CREATE TABLE demo.CashFlow (
    DateKey                INT           NOT NULL CONSTRAINT FK_demo_Cash_Date REFERENCES demo.[Date] (DateKey),
    ScenarioKey            INT           NOT NULL CONSTRAINT FK_demo_Cash_Scenario REFERENCES demo.Scenario (ScenarioKey),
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

/* ------------------------- table documentation ---------------------- */
EXEC sys.sp_addextendedproperty N'MS_Description', N'SYNTHETIC. Daily calendar, Oct-2024 to Sep-2027. Calendar year = fiscal year.', N'SCHEMA', N'demo', N'TABLE', N'Date';
EXEC sys.sp_addextendedproperty N'MS_Description', N'SYNTHETIC. P&L fact at month-end x scenario x account x department x region x product x segment. Costs stored as positive amounts.', N'SCHEMA', N'demo', N'TABLE', N'Financials';
EXEC sys.sp_addextendedproperty N'MS_Description', N'SYNTHETIC. ARR bridge and customer counts per month-end x scenario x region x product x segment.', N'SCHEMA', N'demo', N'TABLE', N'RecurringRevenue';
EXEC sys.sp_addextendedproperty N'MS_Description', N'SYNTHETIC. Month-end headcount by department and scenario.', N'SCHEMA', N'demo', N'TABLE', N'Headcount';
EXEC sys.sp_addextendedproperty N'MS_Description', N'SYNTHETIC. Company-level cash roll-forward by month and scenario.', N'SCHEMA', N'demo', N'TABLE', N'CashFlow';
GO
