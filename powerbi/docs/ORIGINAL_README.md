# Northwind Cloud Software - Financial Analytics (SYNTHETIC DEMO)

> **All data in this project is synthetic.** It was generated algorithmically for a fictional
> multinational B2B SaaS company ("Northwind Cloud Software", EUR). It does not describe any real
> company and must not be used for real financial decisions. Every report page carries a footer
> disclosure, the SQL schema contains a `demo.SyntheticDataNotice` row, and the semantic model
> description repeats the warning.

An end-to-end enterprise FP&A demonstration: a deterministic synthetic data generator, a SQL Server
dimensional model, a Power BI semantic model with 272 explicit measures, and a five-page editable
Power BI report (PBIP / PBIR).

## What is in the project

| Path | Purpose |
|---|---|
| `FinancialAnalysis.pbip` | Power BI project entry point (open this in Power BI Desktop) |
| `FinancialAnalysis.SemanticModel/` | Semantic model (TMDL): 16 tables, 17 relationships, 272 measures |
| `FinancialAnalysis.Report/` | Report (PBIR): 5 pages, custom theme `ExecutiveLedger` |
| `sql/01_create_demo_schema.sql` | Creates the `demo` schema (dimensions + facts) in `FinanceAnalytics` |
| `sql/02_load_dimensions.sql`, `sql/03_load_facts.sql` | Generated data (do not edit; regenerate with the script) |
| `sql/04_validate_demo_data.sql` | 20 accounting / KPI reconciliation checks |
| `scripts/generate_demo_data.py` | Deterministic data generator (fixed seed `20261028`) |
| `scripts/build_report.py` | Deterministic PBIR generator for the report pages and theme |
| `scripts/verify_report_bindings.py` | Offline check that every field used by a visual exists in the model |
| `scripts/export_measure_catalog.py` | Rebuilds `docs/measure_catalog.md` from the model |
| `docs/measure_catalog.md` | Every measure with folder, format, description and DAX |
| `docs/sql_validation_output.txt` | Output of the latest SQL load and reconciliation run |
| `CREATE TABLE dbo.sql` | Original sample table (untouched; `dbo.FinancialActuals` is unchanged) |

A backup of the project as it was before this work is in the sibling folder
`FinancialAnalysis_backup_20261028-172857`.

## The fictional company and its data

* ARR of about EUR 19.0M (Oct 2024) growing to about EUR 28.1M (Sep 2026) and EUR 34.8M by Sep 2027 (Base).
* **Actuals** Oct 2024 - Sep 2026 (24 months), **Budget** for the same 24 months,
  **Forecast** Oct 2026 - Sep 2027 in three cases (Base, Upside, Downside).
* Dimensions: Date (daily), Account (18 GL accounts), Department (8), Region (4), Product (3),
  Customer Segment (3), Scenario (5), plus a P&L layout table.
* Facts (all in schema `demo`):
  * `Financials` - P&L amounts, grain month-end x scenario x account x department x region x product x segment (54,432 rows).
  * `RecurringRevenue` - ARR bridge and customer counts, grain month-end x scenario x region x product x segment (3,024 rows).
  * `Headcount` - month-end headcount by department and scenario (504 rows).
  * `CashFlow` - company-level cash roll-forward by month and scenario (84 rows).
* Coherence rules built into the generator:
  * Subscription revenue = average of opening and closing ARR / 12, per cell.
  * ARR: closing = opening + new business + expansion - contraction - churn; opening(t) = closing(t-1).
  * Payroll = headcount x loaded cost per head (with January merit increases); professional-services
    revenue = consultant headcount x billing rate x seasonal utilisation; commissions follow bookings.
  * Seasonality: quarter-end new-business peaks, December expansion/renewals, August utilisation dip.
  * Story told by the actuals: strong North America enterprise wins in Q2 2025, an EMEA new-business
    slowdown and SMB churn spike in Feb-Jun 2026, hiring that lagged then caught up with plan.
  * Cash: closing cash = opening cash + free cash flow; operating cash flow = EBITDA - cash taxes +
    interest + working-capital change (annual upfront billing builds deferred revenue).
* Costs are allocated to region x product x segment by cost drivers (revenue, new ARR, ARR, product
  intensity). Profitability by region/product is therefore an **allocation view**, not an audited
  segment P&L, and very small cells (for example LATAM Automation Add-ons) can show extreme margins.

## Semantic model

* Star schema: 4 fact tables (`Financials`, `Recurring Revenue`, `Headcount`, `Cash Flow`) related
  many-to-one, single direction, to the dimensions (`Date`, `Scenario`, `Account`, `Department`,
  `Region`, `Product`, `Customer Segment`). Key columns are hidden; base amount columns are hidden
  and exposed only through explicit measures (`discourageImplicitMeasures` is on).
* `Date` is a daily calendar marked as the date table (auto date/time is disabled).
* Disconnected helper tables: `Profit and Loss Line` (drives the P&L matrix), `Period Basis` (MTD/QTD/YTD/R12M selector),
  `ARR Bridge Step` (drives the ARR bridge), `Revenue Sensitivity` and `Cost Sensitivity` (what-if grid).
* Import mode; the source is SQL Server through two M parameters, `Server` (`localhost`) and
  `Database` (`FinanceAnalytics`).
* Scenario handling: actual and budget measures ignore any Scenario filter, so history is stable;
  `(forecast)` measures follow the selected forecast case and default to Base.
* Key definitions (full list in `docs/measure_catalog.md`):
  * **NRR / GRR** (rolling 12 months): (ARR a year ago + expansion - contraction - churn) / ARR a year ago;
    GRR excludes expansion. Approximated from ARR movements across all customers.
  * **CAC** = S&M expense (r12m) / new customers (r12m). **CAC payback** (months) = S&M (r12m) /
    ((new business + expansion ARR) (r12m) x gross margin (r12m)) x 12.
  * **LTV** = ARR per customer x gross margin (r12m) / logo churn (r12m); **LTV : CAC** = LTV / CAC.
  * **Rule of 40** = ARR growth + EBITDA margin (r12m).
  * **YTD / ly / r12m** use standard DAX time intelligence on the marked date table. The cards on the
    first four pages anchor on the last actual month through a page filter (`Period Type = Actual`).

## Report pages

| Page | Content |
|---|---|
| **Executive Overview** | Revenue, EBITDA, EBITDA margin, ARR and cash tiles with variance-to-budget context lines; revenue vs budget vs prior year; EBITDA by quarter; year-to-date variance to budget by P&L line (green/red); key-indicator scorecard |
| **P&L Analysis** | Full P&L matrix (period and YTD: actual, budget, variance, variance %, vs prior year); cost breakdown treemap; gross and EBITDA margin trends; cost structure by quarter |
| **Revenue & SaaS** | ARR, MRR, net new ARR, NRR and LTV:CAC tiles; ARR vs budget; ARR bridge waterfall; revenue by region and customer segment; NRR and GRR trend |
| **Cost & Profitability** | Cost, payroll, gross margin and headcount tiles; departmental spend vs budget; cost structure trend; payroll vs non-payroll; EBITDA margin by region and product; budget variance drivers by account |
| **Forecast & Scenarios** | Next-12-month revenue, EBITDA, ARR and cash tiles for the selected case; history vs Base/Upside/Downside; rolling 12-month outlook; EBITDA by case; cash position; revenue x cost EBITDA sensitivity grid |

Design identity "Executive Ledger": calm light canvas, navy header band with a gold hairline, white
rounded tiles, one blue/teal data palette, green/red reserved for variance, Segoe UI throughout.
Slicers for Year, Region and Product are synchronised across pages.

## Review and fixes (second pass)

Findings from auditing the rendered pages and the calculations, with root causes:

| # | Finding | Root cause | Fix |
|---|---|---|---|
| 1 | KPI values and labels read "€22,1 mlnM"; matrices showed "€2 397 318,28,,M" | **Format strings.** `€#,##0.0,,"M"` (scaling commas after a decimal point) does **not** scale in this model's pl-PL culture: `FORMAT(22145161.83, ...)` returns `€22 145 161,8M`, i.e. an unscaled number with a literal "M". Visuals then added their own automatic unit ("mln"). | All 136 affected measures now use plain euro formats (`€#,##0`, signed `+€#,##0;-€#,##0;€0`); each visual applies explicit display units (M or K) with a set precision. Matrices that cannot apply display units use dedicated `(EUR M)` measures. |
| 2 | EBITDA sensitivity matrix looked wrong | Display only (finding 1). The calculation was correct: the 0% / 0% cell equals the base horizon EBITDA and the +10% / -5% cell matches a hand calculation. | Format fix plus an `(EUR M)` measure; green shading for higher EBITDA. |
| 3 | "Recurring zero" EBITDA margins in the monthly margin chart | Consolidated margin is never zero (4-10%). At region x product level it swings from about -23% to +40% because S&M costs are allocated by quarter-end bookings, and the chart axis was **hard-coded to start at 0**, clipping negative months. | Axis is automatic; the profitability matrix uses rolling-12-month margin to smooth allocation noise. |
| 4 | P&L "vs PY" showed +120% | The period columns summed the whole 24-month selection and compared it with a 12-month prior-year window. | New **Period basis** (month, quarter, year to date, rolling 12 months) with like-for-like prior year; default year to date. Year to date vs prior year is +23.3%. |
| 5 | ARR waterfall ordered by value, "Opening ARR" coloured as an increase, total labelled "Suma" | Waterfall default sort and automatic total. | Rebuilt as an explicit bridge: Opening -> New business -> Expansion -> Contraction -> Churn -> Closing, with `ARR Bridge Check` = 0 for every selection. |
| 6 | Variance bars all red, including underspend | Single colour regardless of meaning. | Colours follow financial meaning: favourable green, unfavourable red; cost overspend red, underspend green; KPI context lines coloured the same way. |
| 7 | Slicers pre-set to one region/product | Selections made in the session persisted through sync groups. | Files carry no selection (consolidated by default). Every page has a synchronised filter strip (Year, Month, Region, Product, Segment) and a **Reset filters** button. |
| 8 | Truncated treemap labels, donut centre text, matrix scrollbars | Visual sizing. | Treemap replaced by a sorted bar chart; donut centre hidden and shows percentages; matrix totals styled out and row padding tightened. |

Audit checks that passed unchanged: YTD equals the sum of months; region, product, segment and month totals equal the grand total; P&L EBITDA equals the cash-flow table EBITDA; ARR opening + net new = closing (also by year); actuals are unaffected by the forecast-case slicer; MTD, QTD, YTD and R12M equal directly filtered sums.

**Period logic (fiscal year = calendar year).** MTD is the last month in the selection; QTD runs from the first month of that quarter; YTD from 1 January; R12M is the 12 months ending at the selected month. The caption beside the filters spells out the exact windows for the current selection. Year, Month, Region, Product and Segment slicers are synchronised across pages.

**Interactions.** The *Revenue by region* bars show a tooltip page (revenue, EBITDA margin, monthly trend for that region). Right-clicking an account on *Cost breakdown by account* or *Main budget variance drivers* offers a drill-through to *Account detail*. Both are helper pages hidden from the navigator.

## Final UX refinement (third pass)

Changes made after reviewing the rendered pages, and how each was checked:

| Area | Change | Checked |
|---|---|---|
| Navigation | Page navigator lists only the five main pages (tooltip and drill-through pages are hidden) | Rendered |
| Executive: EBITDA by quarter | Side-by-side actual/budget columns, no labels; variance and variance % in the tooltip | Rendered (tooltip not hovered) |
| Executive: variance to budget | Overlapped clustered bars with value labels at the bar ends | Rendered |
| P&L | Gross margin and EBITDA margin as two stacked charts with their own labelled scales; actual solid blue, budget dashed grey | Rendered |
| Revenue & SaaS: ARR | Legend names the line styles ("Actual ARR (solid)", "Budget ARR (dashed)") | Rendered |
| Revenue & SaaS: ARR bridge | Explicit order Opening, New business, Expansion, Contraction, Churn, Closing (sort-by column on the step table); wider bars, smaller labels | Rendered |
| Revenue & SaaS: retention | NRR and GRR as two aligned charts, each with a latest-value card and a 100% reference line | Rendered (reference line not visible at this size) |
| Forecast: scenario table | `EBITDA (forecast horizon) vs Base` fixed: it showed the absolute EBITDA because the Base filter was evaluated inside the row's scenario. It is now Base 0 / Upside +EUR 0.67M / Downside -EUR 0.43M, verified in DAX at scenario grain and rendered | Rendered and DAX |
| Forecast: R12M chart | Revenue R12M (blue), EBITDA R12M (teal) and a third fully transparent column of the same height as the teal one. That third series (`EBITDA R12M (with margin label)`) prints the EBITDA margin R12M through its dynamic format string, so each percentage sits above and just right of its teal column and never over a revenue column. Native Power BI cannot offset a label by pixels, so this is the cleanest maintainable alternative | Rendered; labels match DAX (7.2% Sep 2025, 11.2% Sep 2027) |
| P&L matrix: `% of rev.` | Empty for every line except Revenue. `P&L Basis % of Revenue` set `Line Code = "REV"` inside `CALCULATE`, but the matrix rows come from the line-name column of the same table, so the two filters intersected and only the Revenue row survived. The measure now clears the line filter first. Cost of Goods Sold 23.6%, Gross Profit 76.4%, S&M 27.8%, R&D 25.2%, G&A 14.3%, Opex 67.2%, EBITDA 9.2%; the two margin lines stay blank on purpose (they are already percentages) | DAX at line grain and rendered |
| Region tooltip page | Hovering a region bar showed the default tooltip: Desktop reads "Allow use as tooltip" from a top-level `"type": "Tooltip"` on the page, which the generator did not write (only `pageBinding.type`). Now written | Verified live (hover shows revenue, EBITDA margin and the region trend) |
| Forecast: 36-month charts | Category widths set so months are not hidden behind a scrollbar | Rendered (a thin scrollbar remains on the two line charts) |

## How to open and refresh

1. Make sure SQL Server (`localhost`) is running and the `FinanceAnalytics` database has the `demo` schema.
2. Open `FinancialAnalysis.pbip` in Power BI Desktop (close any session that has the project open and
   choose **Don't save** if it holds stale edits).
3. Click **Refresh** once. The model uses Windows authentication to `localhost`.

## How to regenerate everything

```text
python scripts/generate_demo_data.py --write            # rewrites sql/02 and sql/03
sqlcmd -S localhost -d FinanceAnalytics -E -C -b -f 65001 -i sql/01_create_demo_schema.sql
sqlcmd -S localhost -d FinanceAnalytics -E -C -b -f 65001 -i sql/02_load_dimensions.sql
sqlcmd -S localhost -d FinanceAnalytics -E -C -b -f 65001 -i sql/03_load_facts.sql
sqlcmd -S localhost -d FinanceAnalytics -E -C -b -f 65001 -W -i sql/04_validate_demo_data.sql
python scripts/build_report.py                          # rewrites the report pages and theme
python scripts/verify_report_bindings.py
powerbi-report-author validate FinancialAnalysis.Report
```

`01_create_demo_schema.sql` only touches the `demo` schema; the original `dbo` objects are never modified.

## Validation status

| Check | Result |
|---|---|
| SQL reconciliation (`sql/04_validate_demo_data.sql`, 20 checks) | **20 / 20 PASS** on the shipped data - output in `docs/sql_validation_output.txt` |
| Row counts | `Financials` 54,432, `RecurringRevenue` 3,024, `Headcount` 504, `CashFlow` 84, `Date` 1,095 |
| Existing `dbo.FinancialActuals` | Unchanged (3 rows, 275,000.00) |
| Semantic model | 16 tables, 17 relationships, 272 measures; every measure evaluates without error |
| Report (`powerbi-report-author validate`) | 0 errors, 0 warnings; 5 report pages plus 2 hidden helper pages (tooltip, drill-through), 177 visual containers |
| Field bindings (`scripts/verify_report_bindings.py`) | Every table, column and measure used by a visual exists in the model |
| **Rendered review in Power BI Desktop** | All five main pages reviewed after the final pass; navigation, slicer sync, Reset, drill-through and the tooltip page exercised in the live window - see "Known limitations" |

### Headline results (synthetic, refreshed model, actuals through Sep 2026)

| Metric | Value |
|---|---|
| Revenue YTD / budget YTD | EUR 22.15M / EUR 22.69M (-2.4%) |
| EBITDA YTD / budget YTD | EUR 2.04M / EUR 2.89M; margin 9.2% |
| Closing ARR | EUR 28.14M (opening EUR 19.0M + net new = closing, reconciles exactly) |
| NRR / GRR (rolling 12 months) | 107.8% / 92.4% |
| CAC payback (blended) | 18.1 months |
| Closing cash | EUR 19.09M |
| Next-12-month EBITDA (Downside / Base / Upside) | EUR 3.52M / 3.95M / 4.62M |
| Largest YTD cost variances to budget | Professional Fees +24%, Marketing Programs +7%, Customer Success Payroll -4% |

### Known limitations

* **Interactive QA (done in the live Desktop window with simulated mouse input):** page navigation (Ctrl+Click in edit view), Region slicer sync (EMEA selected on Revenue & SaaS carried to Cost & Profitability), Reset filters (cleared the selection and restored totals), drill-through from *Main budget variance drivers* to *Account detail* (Marketing Programs, EUR 1 722 tys. cost, +EUR 117 tys. variance, matches the source bar) with the Back button returning to the source page, and the Region tooltip page. **Not exercised:** the Year, Month, Product and Segment slicers individually (they use the same sync mechanism), and anything in the Power BI service.
* The Headcount KPI always shows the company total: the headcount table has no region key (only department, date and scenario), so a Region selection cannot change it.
* The EBITDA-margin R12M labels sit horizontally beside the short teal columns (the visual ignores label orientation). The legend lists the label series ("EBITDA margin R12M") with no colour marker.
* The scenario comparison and sensitivity tables use small text to fit. *Main budget variance drivers* shows the largest accounts with a scrollbar for the rest; the two forecast line charts keep a thin scrollbar because they hold 36 months.
* An earlier "cyclic reference" error on Refresh was reported but could not be reproduced: engine refresh works. It most likely came from Desktop loading a stale cached model before the new tables were applied; refresh after saving once.
* Profitability by region and product is a cost-allocation view; very small cells can show extreme margins.
* The model keeps the project's original `pl-PL` culture, so numbers display with decimal commas.
* All data is synthetic; nothing was published.
