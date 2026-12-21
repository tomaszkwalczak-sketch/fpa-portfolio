# Data Contract: FinanceHub database

Status: **v1 (frozen 2026-12-02, end of milestone 2.4 and of Phase 2)**. It now changes only under section 6 (additive only; a breaking change needs a versioned object, an updated contract and the owner's approval).
Everything here is binding for the database, Power BI and every app. Data types follow SQL Server / Azure SQL.

## 1. Database and schemas

Database name: **`FinanceHub`** (the same name locally and in Azure). The old database `FinanceAnalytics` is never
used by this project.

| Schema | Owner (who writes) | Readers | Content |
|---|---|---|---|
| `demo` | Seed loader and roll-forward job; and, for the system forecast cases only (`ScenarioKey` 3, 4, 5 in `Financials`, `RecurringRevenue`, `Headcount`, `CashFlow`), `job-official` (the case sync, milestone 5.0) | Apps, `rpt` views | Synthetic history: dimensions, actuals, budget, system forecast (Base/Upside/Downside), supporting history (capex, working capital, pipeline, FX) |
| `plan` | Forecast Studio API (through the objects in section 3.3), jobs | `rpt` views | Drafts, drivers, adjustments, baseline model runs, published versions |
| `ap` | Invoice API (through procedures), cleanup job | `rpt` views, Platform API | Vendors, invoices, lines, journal entries |
| `app` | All APIs (own rows), jobs | APIs | Visitor sessions, AI usage, rate limits, job runs |
| `rpt` | Migrations only (views) | **Power BI**, Platform API | The read model, made of views only |
| `dbo` | Migrations | — | `dbo.SchemaVersion` (applied migrations) |

## 2. General rules
- Amounts are `DECIMAL(18,2)` in EUR, unless the column name ends in `Lcy` (local currency) or `Rate`.
- Revenue and costs are stored as **positive** amounts (the same as the existing model). Sign logic lives in measures
  and in the engine.
- Dates: `DateKey INT` = `yyyymmdd`. Monthly facts use the **month-end** date.
- Timestamps: `DATETIME2(0)` in UTC, with column names ending in `AtUtc`.
- **Exchange rates:** `demo.FxRate.RateToEur` and `ap.Invoice.FxRate` are **units of the foreign currency per 1 EUR** (EUR/USD about
  1.08, EUR/GBP about 0.85; EUR itself is 1). So **EUR = local currency amount / FxRate**, and tax in EUR is `ROUND(TaxAmountLcy / FxRate, 2)`.
  A test (DB-13) checks that posting divides, never multiplies.
- **Fiscal year = October to September, named after the year it ends in** (Oct-26 to Sep-27 is `FY27`). `rpt.Date` carries the fiscal attributes; its older columns `Year`, `Quarter`, `YearQuarter` stay and mean the **calendar** year and quarter. Fiscal quarters hold the same months as calendar quarters (Q1 = Oct-Dec). Budget is built per fiscal year.
- The as-of month is held in `demo.SyntheticDataNotice.ActualsThrough` (a month-end date). Every component reads it
  from there.

## 3. Objects

### 3.1 `rpt` views read by Power BI (contract v1)

Views 1–12 keep **exactly** the column names and types of the existing `demo` tables (see
`database/legacy/01_create_demo_schema.sql`). Power BI only changes `Schema = "demo"` to `Schema = "rpt"`.

| # | View | Grain | Columns | Source |
|---|---|---|---|---|
| 1 | `rpt.Date` | day | DateKey, Date, Year, Quarter, YearQuarter, YearQuarterSort, MonthNumber, MonthName, MonthShort, YearMonth, YearMonthSort, DayOfMonth, IsMonthEnd, PeriodType (`Actual` ≤ as-of < `Forecast`), **+ FiscalYear (`FY27`), FiscalYearSort, FiscalYearStart, FiscalQuarter (`Q1`), FiscalYearQuarter (`FY27 Q1`), FiscalYearQuarterSort, FiscalMonthNumber (1 = October)** (added in V013) | `demo.Date` |
| 2 | `rpt.Scenario` | scenario | ScenarioKey, Scenario, ScenarioType, ScenarioCase, SortOrder, **+ VersionName, ForecastCase, AsOfDate, PublishedAtUtc, PublishedBy, IsOfficial, VersionComment** (all NULL for the 5 demo scenarios) | `demo.Scenario` UNION published versions (3.2) |
| 3 | `rpt.Department` | department | DepartmentKey, Department, CostFunction, SortOrder | `demo` |
| 4 | `rpt.Account` | account | AccountKey, AccountCode, Account, AccountGroup, AccountGroupSort, CostType, DepartmentKey, IsRevenue | `demo` |
| 5 | `rpt.Region` | region | RegionKey, Region, SortOrder | `demo` |
| 6 | `rpt.Product` | product | ProductKey, Product, ProductFamily, SortOrder | `demo` |
| 7 | `rpt.CustomerSegment` | segment | SegmentKey, CustomerSegment, SortOrder | `demo` |
| 8 | `rpt.ProfitAndLossLine` | P&L line | LineKey, LineCode, ProfitAndLossLine, LineType, SortOrder, IndentLevel, IsSubtotal | `demo` |
| 9 | `rpt.Financials` | month × scenario × account × department × region × product × segment | DateKey, ScenarioKey, AccountKey, DepartmentKey, RegionKey, ProductKey, SegmentKey, Amount | `demo.Financials` UNION ALL `plan.PublishedFinancials` |
| 10 | `rpt.RecurringRevenue` | month × scenario × region × product × segment | DateKey, ScenarioKey, RegionKey, ProductKey, SegmentKey, OpeningARR, NewBusinessARR, ExpansionARR, ContractionARR, ChurnedARR, ClosingARR, OpeningCustomers, NewCustomers, ChurnedCustomers, ClosingCustomers | `demo` UNION ALL `plan.PublishedRecurringRevenue` |
| 11 | `rpt.Headcount` | month × scenario × department | DateKey, ScenarioKey, DepartmentKey, Headcount | `demo` UNION ALL `plan.PublishedHeadcount` |
| 12 | `rpt.CashFlow` | month × scenario | DateKey, ScenarioKey, OpeningCash, EBITDA, CashTaxes, InterestIncome, ChangeInWorkingCapital, OperatingCashFlow, CapitalExpenditure, FreeCashFlow, ClosingCash | `demo` UNION ALL `plan.PublishedCashFlow` |
| 13 | `rpt.ForecastAccuracy` | official version × month × metric | ScenarioKey, DateKey, Metric (`Revenue`, `EBITDA`, `ARR`), NaiveValue, StatisticalValue, DriversOnlyValue, ForecastValue, ActualValue | Months of official versions that have since become actual, joined with `plan.PublishedStepValue` |
| 14 | `rpt.ApVendor` | vendor | VendorKey, VendorName, Country, Currency, DefaultAccountKey, IsSeed, **VendorNameShown** (added V022) | `ap.Vendor` |
| 15 | `rpt.ApInvoice` | invoice | InvoiceKey, InvoiceNumber, VendorKey, InvoiceDate, PostingDateKey, DueDate, Currency, NetAmountLcy, TaxAmountLcy, GrossAmountLcy, FxRate, GrossAmount (EUR), Status (`Draft`, `Posted`, `Reversed`), Source (`Upload`, `Generated`, `Seed`), ExtractionConfidence, ProcessingSeconds, AiCostUsd, CreatedAtUtc, PostedAtUtc, **VendorNameShown, InvoiceNumberShown, DocType, PaidBy, VatTreatment** (added V022) | `ap.Invoice` (Draft rows excluded) |
| 16 | `rpt.ApInvoiceLine` | invoice line | InvoiceKey, LineNumber, Description, Quantity, UnitPriceLcy, NetAmount (EUR), TaxRate, AccountKey, DepartmentKey, RegionKey, CodingConfidence, CodingReason, CodingChangedByUser (bit), **DescriptionShown, CodingReasonShown** (added V022) | `ap.InvoiceLine` |
| 17 | `rpt.ApJournalLine` | journal line | JournalEntryKey, InvoiceKey, PostingDateKey, EntryType (`Post`, `Reversal`), LineNumber, LedgerAccountCode, LedgerAccountName, AccountKey (NULL for balance-sheet lines), DepartmentKey, RegionKey, Debit, Credit, PostedAtUtc | `ap.JournalEntry` + `ap.JournalLine` |
| 18 | `rpt.LedgerAccount` | ledger account | LedgerAccountCode, LedgerAccountName, AccountClass (`P&L`, `Balance sheet`), AccountKey | 18 P&L accounts + `ap.BalanceSheetAccount` |

Views read by the Platform API (not by Power BI):

| # | View | Purpose |
|---|---|---|
| 19 | `rpt.OpenInvoices` | Posted, not reversed, not yet matched invoices, used by the Excel workbook. Since V022 it leaves out receipts paid by an employee (`DocType = Receipt`) and has `VendorNameShown`, `InvoiceNumberShown` |

### 3.2 How published versions enter the Power BI model (critical)

Each published version becomes **one extra row in `rpt.Scenario`**:

| Column | Value for a version |
|---|---|
| ScenarioKey | `1000 + VersionId` (the demo scenarios keep keys 1–5) |
| Scenario | `VersionName`, e.g. `FC Nov-26` (official) or `Board case · v1234` (a visitor's version: their name and `· v<VersionId>`) |
| ScenarioType | **`Version`** (never `Forecast`) |
| ScenarioCase | **`Version`** (never `Base`, `Upside` or `Downside`) |
| ForecastCase | The case the visitor published (`Base`, `Upside`, `Downside` or `Custom`) |
| SortOrder | `1000 + VersionId` |

**Why:**
- Existing measures read `Scenario Type = "Forecast"` and `Scenario Case = "Base"` to find the system forecast.
- Versions must therefore never match those values, or they would be added into the existing forecast measures.
- Regression test PBI-03 proves the existing measures are unchanged after versions are added.

Published facts cover **the 12 forecast months of the version only**, at the full grain of views 9–12 (allocated by
`plan.usp_PublishVersion`, section 3.3).

### 3.3 `plan` objects the Forecast Studio API may use

| Object | Kind | API rights | Purpose |
|---|---|---|---|
| `plan.ForecastVersion` | table | SELECT, INSERT, UPDATE (unpublished rows of its own session only; no UPDATE of `IsOfficial`, `IsSeed`, `PublishedAtUtc`, `PublishedBy`) | VersionId, ScenarioKey (computed `1000 + VersionId`), VersionName (up to 30 characters, named `FC <Mon-YY of the first forecast month>`), AsOfDate, Status (`Draft`, `Submitted`, `Approved`, `Published`, `Archived`), ForecastCase, SessionId, IsOfficial, ParentVersionId, Comment, CreatedAtUtc, UpdatedAtUtc, PublishedAtUtc, PublishedBy, EngineVersion, IsSeed, **+ SubmittedAtUtc, ApprovedAtUtc** (V019). **Official versions (V019, enforced in the database):** at most one per `AsOfDate`, dated on a month-end, and never for a month after `demo.SyntheticDataNotice.ActualsThrough` (error 50152). **Saved drafts (V021, milestone 4.9):** **+ SavedName** (`NVARCHAR(30)`, NULL for every existing row) and **SavedAtUtc**. A visitor's saved draft is one more row of their session with a name; the row they work on never has one. Check `CK_plan_ForecastVersion_Saved`: a name needs a time, a session, `Status = Draft`, not official, not seed. Unique per session (`UX_plan_ForecastVersion_SavedName`) |
| `plan.DriverSet` | table | SELECT, INSERT, UPDATE | VersionId, ScenarioId (`base`, `up`, `down`, `ai1`…), ScenarioName, DriversJson (`NVARCHAR(MAX)`, `ISJSON` check), UpdatedAtUtc. ScenarioIds starting with `_` are the app's reserved rows, not scenarios: `_ui` (page state) and `_baseline` (4.2b: chosen baseline methods and the undo record of Align). Readers of scenarios and publishing skip them |
| `plan.Adjustment` | table | SELECT, INSERT, UPDATE, DELETE (Draft versions only) | AdjustmentId, VersionId, AccountCode, Scope (region or department), MonthsJson, AdjType (`increase`, `decrease`, `replace`, `shift`), Unit (`eur`, `pct`), Amount, Spread (`perMonth`, `total`), TargetMonth, Comment (required), Source (`Manual`, `AI`), IsActive |
| `plan.Acknowledgement` | table | SELECT, INSERT, DELETE | VersionId, NoteId, NoteText, Comment, CreatedAtUtc |
| `plan.ModelRun` | table | SELECT | Written by the baseline job (`apps/forecast-studio/jobs/baseline`): RunId, AsOfDate, SeriesKey (`<account code>:<region>` for subscription revenue 4010, `<account code>:All regions` for the other ten accounts: 14 series since 4.10e1, 44 before; a change of content, not of structure), Method (`AutoETS`, `AutoARIMA`, `Theta`, `SeasonalNaive`, `Ensemble`), IsSelected (the most accurate method of the series, one per series and run), WAPE and Bias in percent, MASE (the method's error over the 6 test months divided by the error of the Naive benchmark, the last training month repeated, over the same months), BacktestJson (the 6 test months), ForecastJson (12 months with an 80% band; for the ensemble the band is the mean of the three bands, an approximation), FallbackUsed, RunAtUtc. **Added by V017 (4.2a):** RunBatchId (one id per run), InputHash, HistoryMonths, SeasonalUsed, FallbackMethod, FallbackReason, LibraryVersion. The latest run is the batch with the newest RunAtUtc |
| `plan.Setting` | table | SELECT | Key/value settings (SettingKey, SettingValue, Description): covenant limits, working-capital parameters derived from history, publish limits. The minimum LTM EBITDA covenant is stepped: one row per test date `Covenant.MinLtmEbitda.<yyyy-mm-dd>` plus `Covenant.MinLtmEbitda.FlatAfter` for every later test date; the engine reads the threshold for each quarter-end from there. `Fx.BudgetRateUsd` (V018): the EUR/USD the Budget assumes, USD per 1 EUR, shown for comparison only (no calculation uses it). `AiDailyCap` and `AiDailyBudgetUsd` (V020): AI runs and US dollars a day for all visitors together |
| `plan.vw_AllocationMix` | view | SELECT | Last-12-months actual mix used to allocate forecasts to full grain |
| `plan.PublishedFinancials`, `plan.PublishedRecurringRevenue`, `plan.PublishedHeadcount`, `plan.PublishedCashFlow` | tables | **none** (written only by the procedure) | VersionId plus the same columns as views 9–12 without ScenarioKey |
| `plan.PublishedStepValue` | table | **none** (written only by the procedure) | VersionId, DateKey, Metric, Step (`Naive`, `Statistical`, `DriversOnly`, `Final`), Value. Used for forecast value added. `Naive` = the last actual month repeated for all 12 months (Revenue, EBITDA and ARR) |
| `plan.usp_PublishVersion` | procedure | EXECUTE | Inputs: `@VersionId INT`, `@SessionId UNIQUEIDENTIFIER`, `@PayloadJson NVARCHAR(MAX)` (engine output at engine grain, schema in FORECAST_STUDIO.md, section 4.9), `@PublishedBy NVARCHAR(40)`. In one transaction it: (1) checks the version is the session's own and not yet published; (2) checks the publish limits in `plan.Setting`; (3) validates the payload (12 months, all 18 accounts, the ARR bridge closes, cash rolls forward); (4) allocates to full grain with `plan.vw_AllocationMix`; (5) writes the 4 published tables and `plan.PublishedStepValue`; (6) sets Status = `Published`; (7) archives the oldest visitor versions above the cap. It returns check totals (revenue, EBITDA, closing ARR, closing cash) that must equal the payload's totals within €1 |
| `plan.usp_ArchiveVersion` | procedure | EXECUTE (own session) | Removes a visitor version from `rpt` |
| `plan.usp_DeleteStaleDrafts` | procedure | EXECUTE (`role_jobs` only) | Added by V016 (4.1b closeout). `@OlderThanDays INT = 30` (at least 1, else error 50031). Deletes visitor versions that were never published (`Draft`, and since V019 `Submitted` and `Approved`; not official, not seed, with a session) whose session no longer exists or was last seen more than that many days ago, together with their `plan.DriverSet`, `plan.Adjustment` and `plan.Acknowledgement` rows, in one transaction; a draft that another version names as its parent stays. Published, archived, official and seed versions are never touched. Returns one row `DraftsDeleted`. Called by `jobs/nightly_cleanup.py` before it deletes old sessions |
| `plan.usp_DeleteSavedDraft` | procedure | EXECUTE | Added by V021 (4.9). `@VersionId INT`, `@SessionId UNIQUEIDENTIFIER`. Deletes one saved draft of that session with its driver sets, adjustments and acknowledgements in one transaction; anything else (another session's, a working draft, a published or official version, a missing id) is error 50032 and changes nothing. `role_forecast` has no DELETE on `plan.ForecastVersion` or `plan.DriverSet`, so this is the only way an app removes them. The limit per session is the `plan.Setting` row `Draft.MaxSavedPerSession` (5). Saved drafts are removed by `usp_DeleteStaleDrafts` with the rest of an idle session |

### 3.4 `ap` objects (Phase 5; created in Phase 1 so Power BI pages can be built with sample data)

| Object | Purpose |
|---|---|
| `ap.Vendor` | VendorId, VendorName, NormalizedName, Country, Currency, DefaultAccountCode, IsSeed |
| `ap.Invoice` | Header fields as in view 15, plus SessionId, FileBlobPath, ExtractionJson, ExpiresAtUtc; since V022 DocType (`Invoice`, `Receipt`), PaidBy (`Company`, `Employee`), VatTreatment (`Deductible`, `NonDeductible`, `ReverseCharge`), AcceptedMissingJson, DuplicateReason, VatCheckJson |
| `ap.InvoiceLine` | Lines as in view 16, plus AiAccountCode (the AI's original proposal, kept for accuracy KPIs) |
| `ap.JournalEntry`, `ap.JournalLine` | Written **only** by the procedures below |
| `ap.BalanceSheetAccount` | 1010 Bank, 1420 Input VAT, 2010 Accounts Payable, 2220 Output VAT (reverse charge), 2310 Employee reimbursements (the last two added by V022) |
| `ap.usp_EnsureVendor @VendorName, @NormalizedName, @Country, @Currency, @DefaultAccountCode = NULL` | Added by V022, `EXECUTE` for `role_invoices`. Returns the `VendorId` of the vendor with that normalised name, or creates a visitor vendor (`IsSeed = 0`). `role_invoices` has no INSERT right on `ap.Vendor` |
| `ap.usp_PostInvoice @InvoiceId, @SessionId, @PostingDate = NULL` | Creates a balanced entry: debit each line's P&L account (net EUR), debit 1420 (tax), credit 2010 (gross). Rejects the entry if debits ≠ credits or the invoice is not Draft. Posting date = today (UTC), inside the open period (after as-of). `@PostingDate` is accepted **only** when `Source = 'Seed'` and the caller is `db_owner` or `role_jobs`; any other caller who passes it is rejected |
| `ap.usp_ReverseInvoice @InvoiceId, @SessionId, @Reason, @PostingDate = NULL` | Creates the mirror entry and sets Status = `Reversed`. Same posting-date rule as above; the reversal cannot be dated before the original posting |
| `ap.usp_Cleanup` | Deletes visitor invoices older than 30 days or beyond the newest 300; never deletes `IsSeed`/`Source = 'Seed'` rows. Since V022 it also deletes the visitor vendors (`IsSeed = 0`) of the deleted invoices that have no invoice left; the result is `InvoicesDeleted, VendorsDeleted` |

### 3.5 `app` objects
`app.Session` (SessionId, CreatedAtUtc, LastSeenAtUtc, IpHash, TurnstileOk; `IpHash` is a salted hash, never an address, and the nightly cleanup sets it to NULL before it is 48 hours old), `app.AiUsage` (SessionId, Feature, Model,
InputTokens, OutputTokens, CostUsd, CreatedAtUtc), `app.RateLimit`, `app.JobRun` (JobName, StartedAtUtc,
FinishedAtUtc, Status, Message).

## 4. Identities and permissions

The same database roles exist locally and in Azure. Locally each role has a SQL login for testing; in Azure each app
uses its **managed identity**.

| Role | Used by | Rights |
|---|---|---|
| `role_reader` | Power BI (`pbi_reader` login) | SELECT on schema `rpt` only |
| `role_forecast` | Forecast Studio API (`id-forecast`) | SELECT on `demo`, `rpt`; the `plan` rights in 3.3; EXECUTE on the `plan` procedures; own rows in `app` |
| `role_invoices` | Invoice API (`id-invoices`) | SELECT on `demo` dimensions and `demo.FxRate`, `ap.Vendor` (and EXECUTE `ap.usp_EnsureVendor`), `ap.BalanceSheetAccount`; SELECT, INSERT, UPDATE `ap.Invoice` and `ap.InvoiceLine` (Draft only, enforced by triggers; no UPDATE of `Status`, `Source`, `PostingDateKey`, `PostedAtUtc`); EXECUTE `ap.usp_PostInvoice`, `ap.usp_ReverseInvoice`; own rows in `app`. UPDATE is limited by column (see the guards below) |
| `role_platform` | Platform API (`id-platform`) | SELECT on `rpt.OpenInvoices`, `rpt.ApVendor`; own rows in `app` |
| `role_jobs` | Jobs (`id-jobs`) | Write `demo` (roll-forward), `plan.ModelRun`, official versions (including DELETE on `plan.DriverSet`, V015), UPDATE of the one column `app.Session.IpHash` (V019, to remove network hashes), EXECUTE `plan.usp_DeleteStaleDrafts` (V016: the nightly removal of stale visitor drafts; the role gets no DELETE on `plan.ForecastVersion`, `plan.Adjustment` or `plan.Acknowledgement`), UPDATE `plan.Setting` (derived working-capital settings); EXECUTE cleanup procedures and the posting procedures (so seed invoices can be dated) |
| `db_owner` (migrations) | Owner locally (Windows auth); the GitHub Actions deploy identity in Azure | DDL. Never used by a running app |

**Database-level guards (V011, V012; tested in `test_guards.py`).** The rules that the API enforces are also enforced by the database:
- **`ap.Invoice` and `ap.InvoiceLine`:** triggers reject INSERT of a non-draft invoice, and UPDATE or DELETE of any row whose invoice is not
  `Draft`, unless the change is made inside `ap.usp_PostInvoice`, `ap.usp_ReverseInvoice` or `ap.usp_Cleanup`. Those procedures open a guard
  (`ap.usp_GuardOpen`: a fresh GUID in `SESSION_CONTEXT(N'ap_guard')` and in the private table `ap.ProcGuard`); the trigger needs both to
  match, so an app that sets `SESSION_CONTEXT` itself gains nothing. No role has any right on `ap.ProcGuard` or the guard procedures.
  Maintenance tools run by `db_owner` (seed loader, test clean-up) switch the two triggers off for the length of one block
  (`tools/guards.py`). `role_invoices` has **DENY UPDATE on `Status`, `Source`, `PostingDateKey` and `PostedAtUtc`** (so its UPDATE right is
  per column, no longer on the whole table).
- **`plan.ForecastVersion`:** `role_forecast` has **DENY UPDATE on `IsOfficial`, `IsSeed`, `PublishedAtUtc` and `PublishedBy`**. A trigger keeps
  the states honest for every caller: a version becomes `Published` only when its published rows exist, `Archived` only from `Published` and
  only when its published rows are gone, and a published or archived version cannot move back; a `role_forecast` member cannot insert a
  version that is official, seed, published or archived. `Status` stays updatable, because the API moves a draft through Submitted and Approved.
- **Note for the apps:** SQL Server does not allow `OUTPUT INSERTED.<col>` without `INTO` on a table that has a trigger
  (`ap.Invoice`, `ap.InvoiceLine`, `plan.ForecastVersion`). Use `OUTPUT INSERTED.<col> INTO @table` or `SCOPE_IDENTITY()` in the same batch.

**No app role has ALTER, CREATE, DROP or rights on `dbo`.** Contract test DB-12 checks this, by creating temporary users `WITHOUT LOGIN` in each role and comparing what each role can do with every object in the six schemas. Migrations create the roles and grants only; no users, logins or passwords (see DEPLOYMENT.md).

## 5. Contract tests (`database/tests/test_contract.py`)
They run on every pull request and after every deploy:
1. Every view in 3.1 exists with exactly the listed columns and compatible types.
2. Every view returns rows; views 9–12 return rows for every scenario in `rpt.Scenario`.
3. `rpt.Scenario` has no version row with `ScenarioType` or `ScenarioCase` in (`Forecast`, `Base`, `Upside`, `Downside`).
4. Accounting checks: the ARR bridge closes for every row; cash rolls forward; every journal entry balances.
5. The permissions matrix in section 4 is in force: each role can do what is listed and nothing more.

## 6. Change rules
1. **Additive only:** new tables, new views, and new nullable columns are allowed.
2. **Never:** rename, delete, change a column's type, or change a column's meaning.
3. **Breaking need:** create a versioned object (`rpt.v2_Financials`), migrate Power BI to it, and only then retire
   the old one in a later release.
4. Every change: a migration, plus this file updated, plus the contract tests updated and passing, plus a line in the
   change log below.

## 7. Change log
| Version | Date | Change |
|---|---|---|
| draft v1 | 2026-11-17 | First version |
| draft v1 (1.3) | 2026-11-30 | Milestone 1.3 objects created (migrations V003-V010): `plan`, `ap`, `app` tables, the 19 `rpt` views, `plan.fn_AllocationMix` and `plan.vw_AllocationMix`, the five procedures, roles and grants. **Additive clarifications of the draft:** `plan.ForecastVersion.ScenarioKey` (computed) and `IsSeed`; `VersionName` limited to 30 characters (the width of `Scenario.Scenario`); `plan.Adjustment.ScenarioId` (nullable); `ap.Invoice.MatchedAtUtc` (for `rpt.OpenInvoices`); table keys named `...Id` and exposed as `...Key` in the views; `rpt.ApInvoiceLine` hides lines of Draft invoices; `rpt.OpenInvoices` columns (InvoiceKey, InvoiceNumber, VendorKey, VendorName, InvoiceDate, DueDate, Currency, GrossAmountLcy, GrossAmount, PostingDateKey, PostedAtUtc); optional `@PostingDate` on the two posting procedures (seed invoices only, `db_owner` or `role_jobs` only); steps in the publish payload may include ARR (optional); grants added: `role_invoices` SELECT on `demo.FxRate`, `ap.Invoice`, `ap.InvoiceLine`; `role_jobs` UPDATE `plan.Setting`, EXECUTE `ap.usp_PostInvoice` and `ap.usp_ReverseInvoice`. **Settings:** stepped minimum LTM EBITDA covenant (Dec-26 2.50M, Mar-27 2.75M, Jun-27 3.00M, Sep-27 3.35M, flat after); `demo` now also holds `Capex`, `WorkingCapital`, `Pipeline`, `PipelineDeal`, `FxRate` (milestone 1.2). Contract tests: `test_contract.py`, `test_permissions.py` |
| draft v1 (1.4, step 0b) | 2026-11-30 | **Naive benchmark** = the last actual month repeated for all 12 months, for Revenue, EBITDA and ARR (`plan.PublishedStepValue`, Step `Naive`); seasonal naive is only a candidate model in Forecast Studio. **One documented exception to "written only by the procedure":** `database/seed/load_samples.py --refresh-naive` rewrites the `Naive` step values of the seed versions (`IsSeed = 1`) directly in `plan.PublishedStepValue`, as `db_owner`, so the 3 sample versions follow the new definition without changing their keys. No schema change |
| draft v1 (1.4, step 0a) | 2026-11-30 | **Hardening in the database (migrations V011, V012):** new internal objects `ap.ProcGuard` (table), `ap.usp_GuardOpen` and `ap.usp_GuardClose` (procedures), no grants to any role; triggers `ap.trg_Invoice_Guard`, `ap.trg_InvoiceLine_Guard`, `plan.trg_ForecastVersion_Guard`; `usp_ReverseInvoice` and `usp_Cleanup` re-created with the guard (same behaviour); DENY UPDATE on `ap.Invoice` (`Status`, `Source`, `PostingDateKey`, `PostedAtUtc`) for `role_invoices` and on `plan.ForecastVersion` (`IsOfficial`, `IsSeed`, `PublishedAtUtc`, `PublishedBy`) for `role_forecast`. The two UPDATE rights are now per column. Apps must not use `OUTPUT INSERTED.x` without `INTO` on these three tables. Section 4 and the permission-matrix test updated; new tests `test_guards.py` |
| draft v1 (1.4) | 2026-11-30 | **Jobs (no schema change):** `jobs/rollforward.py` and `jobs/nightly_cleanup.py`, both writing `app.JobRun` rows (`JobName` `rollforward` / `nightly_cleanup`). **Data rules the roll-forward adds, all additive:** (1) `demo.SyntheticDataNotice.ActualsThrough` moves to the last fully closed calendar month; `demo.Date` grows by one month per roll (always 12 months past the as-of) and `PeriodType` follows; (2) the three system forecast cases always cover the 12 months after the as-of month: the rolled month leaves them, they restart from the new actual closing balances and get one new far-end month (their row keys for the remaining months are unchanged); (3) **`Budget` covers every month up to the end of the fiscal year (Oct-Sep) of the as-of month**, so Budget rows exist for months after the as-of (FY27, Oct-26 to Sep-27, was created by the first roll); Power BI measures must not assume Budget ends at the as-of; (4) one official version `FC <Mon-YY of the first forecast month>` (`IsOfficial` = 1, `IsSeed` = 0, `PublishedBy` = `System (monthly job)`) is published per as-of month through `plan.usp_PublishVersion`; (5) `demo.PipelineDeal` holds the open deals of the next 3 months (resolved deals leave, a new cohort arrives); (6) the derived working-capital settings in `plan.Setting` are recomputed on every roll. History up to the previous as-of is never changed (DB-05). **Seed-state database:** `tools/build_seed_db.py` builds `FinanceHub_seed` (migrations + seed + samples, no roll) for exact comparisons and the Power BI regression |
| draft v1 (2.2) | 2026-11-30 | **`rpt.Date` gets 7 additive fiscal columns (migration V013, `ALTER VIEW`):** FiscalYear, FiscalYearSort, FiscalYearStart, FiscalQuarter, FiscalYearQuarter, FiscalYearQuarterSort, FiscalMonthNumber. Existing columns unchanged (tests: `test_fiscal_date.py`, `test_contract.py`). Power BI uses them for the Year and quarter slicers and for fiscal year-to-date |
| draft v1 (2.2 review) | 2026-12-01 | **Data fix only, no schema change (migration V014):** the comment of official versions no longer says "simple", and backfilled official versions get the publish time of a regular one (3rd of the month after the as-of month, 06:00 UTC). The seed loader and `jobs/rollforward.py` write the same values to new versions. Contract objects are unchanged (test: `test_version_metadata.py`) |
| **v1 (frozen)** | 2026-12-02 | **The contract is frozen as v1 at the end of milestone 2.4 (Phase 2, Power BI).** No schema change in 2.3 or 2.4. Verified at the freeze: the 19 `rpt` views and the objects of section 3 exist as listed; the Power BI model reads only `rpt.*`; DATA_CONTRACT tests (`test_contract.py`, `test_permissions.py`, `test_guards.py`, `test_fiscal_date.py`, `test_version_metadata.py`) pass on the rolled `FinanceHub` (as-of 2026-11). The only test change of 2.4 is `test_version_metadata.py`: a job version that was the newest when its roll ended keeps the real time of that run (found in `app.JobRun`) instead of the planned 06:00 UTC; the data was not touched. From here on section 6 applies: additive only, a breaking need means a versioned object (`rpt.v2_...`), and every change needs a migration, this file, the contract tests and a change-log line |
| v1 (3.3) | 2026-12-02 | **Additive grant (migration V015):** `role_jobs` may DELETE rows of `plan.DriverSet`, which the monthly roll-forward needs when it publishes the official version (found by running the job as `role_jobs` for the first time, `test_rollforward_as_role.py`). No object is added, renamed or removed. The contract stays v1. |
| v1 (4.1b closeout) | 2026-12-06 | **Additive procedure (migration V016):** `plan.usp_DeleteStaleDrafts`, `EXECUTE` for `role_jobs` only (section 3.3). Found while checking the leftover draft row of a live test: the nightly cleanup deleted sessions after 30 days but never the visitor drafts Forecast Studio saves (a draft stayed after its session was gone). The job role gets no table `DELETE` rights for this; the procedure can remove nothing but stale visitor drafts. No object is added to `rpt`, renamed or removed. The contract stays v1. |
| v1 (4.2a) | 2026-12-07 | **Additive columns on `plan.ModelRun` (migration V017):** RunBatchId, InputHash, HistoryMonths, SeasonalUsed, FallbackMethod, FallbackReason, LibraryVersion, all NULL-able, plus the index `IX_plan_ModelRun_Batch`. The table itself exists since V003 (section 3.3); its grants are unchanged (`role_forecast` SELECT, `role_jobs` SELECT, INSERT, UPDATE, DELETE). The baseline job writes it as `id-jobs`. Nothing is added to `rpt`, renamed or removed. The contract stays v1. |
| v1 (4.2b) | 2026-12-08 | **No schema change.** `plan.DriverSet` gets a second reserved ScenarioId, `_baseline` (next to `_ui`), written by the app for visitor drafts. The contract stays v1. |
| v1 (4.3b) | 2026-12-10 | **Additive setting (migration V018):** one `plan.Setting` row, `Fx.BudgetRateUsd` (1.08), read by the app and shown next to the forecast exchange rate. No schema, view or permission change. The contract stays v1. |
| v1 (4.7) | 2026-12-10 | **Additive (migration V019):** `plan.ForecastVersion.SubmittedAtUtc` and `ApprovedAtUtc` (NULL-able); the check `CK_plan_ForecastVersion_OfficialMonthEnd`, the filtered unique index `UX_plan_ForecastVersion_OfficialMonth` and the trigger `plan.trg_ForecastVersion_Official` (one official version per closed month); `plan.usp_DeleteStaleDrafts` also removes stale `Submitted` and `Approved` visitor versions; `role_jobs` may UPDATE `app.Session.IpHash`. The nightly cleanup also hides visitor versions older than 30 days (through `plan.usp_ArchiveVersion`). No view changes; nothing renamed or removed. The contract stays v1. |
| v1 (4.7) | 2026-12-10 | **Official versions, no schema change:** they are published by the Forecast Studio job `job-official` (app engine, `EngineVersion` 1.0.0) instead of by `jobs/rollforward.py` (sample engine, `sample-0.1`), through `plan.usp_PublishVersion`, with one `plan.DriverSet` row (`base`). New `app.JobRun.JobName` value `official_version` (a publishing run's message starts `published <version name>:`). Same names, comment and publisher text as before; no new right for `role_jobs`. The contract stays v1. |
| v1 (4.7, publishing) | 2026-12-11 | **No schema change.** How the Forecast Studio API uses the version row: `Submit` and `Approve` set `Status`, `SubmittedAtUtc`, `ApprovedAtUtc`; a changed forecast returns it to `Draft` and blanks both. At publish the API writes `VersionName` (the visitor's name plus `· v<VersionId>`, 30 characters in all) and `Comment`, and passes the nickname or `Visitor` as `@PublishedBy`; these three are the only visitor texts that reach `rpt`, and they are filtered. A new draft made after a publish is a new row (`ParentVersionId` = the published one when it starts from it) |
| v1 (4.8) | 2026-12-11 | **Additive settings (migration V020):** two `plan.Setting` rows, `AiDailyCap` (60) and `AiDailyBudgetUsd` (0.60). **How Forecast Studio uses `app.AiUsage`, no schema change:** one row per call to Claude, written with the worst possible cost before the call and updated with the real tokens (input includes cached tokens) and cost after it; `Feature` is `scenario`, `commentary` or `bridge`, with `-retry` for a second attempt. No text is stored. No view or permission change. The contract stays v1. |
| v1 (4.10j) | 2026-12-15 | **No schema change.** `plan.ForecastVersion.EngineVersion` is `1.1.0` for versions made by the new engine (the January price increase reaches the January renewals only). The first official version made by it (FC Jan-27) has the sentence "Method change: the January price increase now applies to January renewals only." appended to its `Comment` (`rpt.Scenario.VersionComment`, at most 200 characters). The contract stays v1. |
| v1 (4.11a) | 2026-12-15 | **No schema change.** `plan.ForecastVersion.EngineVersion` is `1.2.0` for versions made by the engine with fractional hiring and collection from the measured days. The `Comment` of the first official version made by it (FC Jan-27) names every method change since FC Dec-26: "Method change: price increase on January renewals only; hiring keeps fractions of people; customer collection from measured days." (at most 200 characters). The contract stays v1. |
| v1 (5.0) | 2026-12-16 | **No schema change, no new right.** The system forecast cases in `demo` (Base, Upside, Downside, `ScenarioKey` 3, 4, 5) are now written from the Forecast Studio engine by `job-official` after it has published the official version (`app/case_sync.py`): same tables, same grain (month x account x department x region x product x segment; ARR bridge by region x product x segment; headcount by department; cash by month), same columns, only the values change. `role_jobs` already had INSERT, UPDATE and DELETE on schema `demo` (V009). The rows are the ones `plan.usp_PublishVersion` would store for a version published with that case's drivers, so Power BI's Base, Upside and Downside equal the app's. Customer segments are not in the engine: they are the actual mix of the last 12 months (`plan.fn_AllocationMix`), as for every published version. The seed and the roll-forward still write the same rows (the roll re-bases them; the sync of the same day replaces them, DATA_PLATFORM.md). |
| v1 (4.9a) | 2026-12-12 | **Additive (migration V021):** `plan.ForecastVersion.SavedName` and `SavedAtUtc` (NULL-able), the check `CK_plan_ForecastVersion_Saved`, the filtered unique index `UX_plan_ForecastVersion_SavedName`, the procedure `plan.usp_DeleteSavedDraft` (`EXECUTE` for `role_forecast`) and the setting `Draft.MaxSavedPerSession` (5). Saved drafts are `Draft` rows of a visitor session, so `usp_DeleteStaleDrafts` removes them with the session and no `rpt` view or Power BI object sees them (they are never `Published`). The API checks for the column before it uses it, so it also runs on a database that has not got V021 yet. The contract stays v1. |
| v1 (5, I1) | 2026-12-20 | **Additive (migration V022), AI Invoice Studio.** `ap.BalanceSheetAccount` 2220 and 2310; `ap.Invoice` columns DocType, PaidBy, VatTreatment (all with defaults that describe every existing invoice), AcceptedMissingJson, DuplicateReason, VatCheckJson; `ap.usp_PostInvoice` keeps its name and signature and posts four cases (deductible VAT, non-deductible VAT in the cost, EU reverse charge with 1420 and 2220, employee payable on 2310) and rejects a visitor invoice with a net above `Ap.ApprovalLimitEur` (EUR 50,000, error 50116; the net is the larger of the line total in EUR and the header net converted at the invoice's `FxRate`; seed invoices exempt) and a reverse-charge invoice that shows VAT (50117); `ap.usp_Cleanup` also removes orphaned visitor vendors; new procedure `ap.usp_EnsureVendor`; "...Shown" columns on `rpt.ApVendor`, `rpt.ApInvoice`, `rpt.ApInvoiceLine`, `rpt.OpenInvoices` (uploads show "Visitor upload", "... " + the last 4 characters, "(hidden)"; the old columns stay); `rpt.OpenInvoices` leaves out employee receipts; five `plan.Setting` rows (`Ap.ApprovalLimitEur` 50000, `Ap.AiDailyCap` 20, `Ap.AiDailyBudgetUsd` 0.60, `Ap.AiPerSessionHour` 5, `Ap.AiPerNetworkDay` 15). The contract stays v1. |
