# Forecast Studio: application specification

Status: approved design (mockup v3, 2026-11-14). Build in Phase 4, after the data contract is frozen (end of Phase 2)
and the cloud foundation works (Phase 3).

- **Mockup:** `docs/mockups/forecast-studio-v3.html`. Open it in a browser; it runs without a server. It defines the
  **look, layout, wording and behaviour**. Its numbers and its JavaScript engine are placeholders; this document
  defines the real logic.
- **Data:** `DATA_CONTRACT.md`. **Hosting:** `DEPLOYMENT.md`. **Tests:** `ACCEPTANCE.md` (FS-*).

## 1. Purpose

Forecast Studio is a rolling 12-month forecasting tool for the synthetic SaaS company. A visitor (playing the FP&A
manager) works through 7 steps:

1. **Baseline**: what statistics expects from history alone.
2. **Drivers**: the business view (revenue, people, costs, capex, FX).
3. **Adjustments**: one-off management judgements.
4. **Scenarios**: Base, Upside, Downside, and AI-generated scenarios.
5. **Cash**: cash flow and bank covenants.
6. **P&L**: a detailed review, with an export to Excel.
7. **Publish**: checks, approval and publishing to the database. The version appears in Power BI.

The **Home** page summarises the result and lists what needs attention.

**What it must prove to a recruiter:**
- real FP&A logic (ARR bridge, driver-based planning, cash conversion, covenants, forecast value added);
- clean engineering (one Python engine, a typed API, tests);
- sensible use of AI, where AI proposes and explains but code calculates and verifies.

## 2. Global layout and behaviour (all pages)

| Element | Behaviour |
|---|---|
| **Left rail** | 8 icons with labels: Home, Baseline, Drivers, Adjust, Scenarios, Cash, P&L, Publish. The current page is highlighted |
| **Top bar: brand** | "Forecast Studio" |
| **Top bar: version pill** | Shows `<version name> · <scenario> · <status>`, e.g. `FC Oct-26 · Base · Draft`. Clicking opens a popover with: (1) **Scenario shown on every page**, a segmented control listing all scenarios (Base, Upside, Downside, AI scenarios); (2) **Work on**: your draft (with **Save as…**, usable at any time) and your saved drafts (click one to open a copy); (3) **Compare with**: the last official forecast and your own published version (click to look at it read-only on every page; a bar at the top says so and has **Back to your draft**) and the Budget (grey, locked, not clickable; a tooltip says why); (4) **Start again with…** (the default drivers, the last official forecast or your own published version; replaces your draft. Changes that exist nowhere else wait under Work on as **Unsaved draft** (4.10f); you are asked whether to save only when one already waits there) |
| **Top bar: save state** | "Saving…" / "Saved". The draft autosaves 1 s after the last change |
| **Top bar: AI allowance** | "N AI runs left this hour" (section 6.4) |
| **Top bar: help (?)** | Starts a 7-step guided tour that highlights the rail items with one sentence each |
| **Top bar: avatar** | The first letter of the visitor's nickname, or "V" |
| **(?) tooltips** | Every card title and KPI has a (?) icon. It shows the explanation text from the mockup on hover and on keyboard focus |
| **Banner (first visit)** | "All data is synthetic. What you publish is visible to other visitors in Power BI." Dismissible |
| **Cold start** | The layout renders immediately. Until `/health` answers, data areas show skeletons and "Starting the forecast engine…". After 30 s: "Still waking up, this takes up to a minute after a quiet period" with a retry |
| **Errors** | Any API error shows a toast in plain English, plus a "Details" link (error id for the logs). Never a blank page |
| **Number formats** | € with K/M suffixes in tiles and charts (`€36.2M`, `€410K`); tables in € thousands with thousand separators; percentages with 1 decimal; negative numbers with a minus sign `−`; favourable changes green, unfavourable red (for costs, higher is red) |
| **Months** | Labels like `Oct 26`. Quarter labels like `Q4 26`. **Nothing is hard-coded**: month 1 is the month after the as-of month (`demo.SyntheticDataNotice.ActualsThrough`) |
| **Screen sizes** | Designed for 1280 px and wider. From 1024 px everything still works, and tables scroll inside their cards. Below 768 px a notice says "Best on a laptop or desktop"; Home stays readable. Never a horizontal scroll of the whole page |
| **Accessibility** | Every control reachable by keyboard; icons have labels; contrast at WCAG AA; charts have a table alternative (the tables on each page) |

**Progress (7 steps):**
- A step counts as done once the visitor has opened its page in this draft.
- Home shows "N of 7 steps done", a progress bar, and **Continue: <next step>**, which goes to the first step not yet
  done.

## 3. Data loaded at start (`GET /api/forecast/bootstrap`)

| Data | Source | Use |
|---|---|---|
| As-of month, the 12 forecast months, the last 12 actual months | `demo.SyntheticDataNotice`, `demo.Date` | Timeline everywhere |
| Dimensions (regions, products, segments, departments, 18 accounts with group and cost type) | `demo` | Labels, account picker |
| Actuals, last 12 months: P&L by account × region × product × department; ARR bridge by region × product; headcount by department; cash flow; capex by category; working capital; pipeline by region; **open deals (`demo.PipelineDeal`)**; FX | `demo` (ScenarioKey 1) | Charts, quarterly table, P&L actual columns, default drivers |
| Actuals 13–24 months back, for the same accounts | `demo` | Prior-year seasonality, year-on-year |
| Budget for the forecast window | `demo` (ScenarioKey 2) | Compare lines and columns |
| System forecast Base/Upside/Downside | `demo` (3–5) | Reference only (not editable) |
| Last official published version, with its totals and series | `rpt` | "vs FC <name>" comparisons |
| Baseline results (best method per series, all methods' metrics, forecast with an 80% band) | `plan.ModelRun` (latest run) | Baseline page, anomalies, statistics gap |
| Settings (covenants, working-capital parameters, tax, interest, limits) | `plan.Setting` | Engine and checks |
| The visitor's draft (drivers per scenario, adjustments, acknowledgements) | `plan.*` | Restores work |

## 4. The calculation engine (Python, `apps/forecast-studio/api/engine/`)

The engine is a pure function: `calculate(history_state, drivers, adjustments, settings) -> Result`. It has no
database access, so it is easy to test. It runs for every scenario on each `POST /calculate`. The mockup's JS
`engine()`, `applyAdj()` and `cashCalc()` show the intended logic. **Port it faithfully** (golden test in
section 10, milestone 4.1), then replace the mockup's placeholder inputs with values derived from the database
(4.2).

Month index `m = 0..11` = the 12 forecast months. `JAN` = the index of the first January in the window (or none).

### 4.1 Drivers (the editable state, stored as JSON in `plan.DriverSet`)

| Group | Driver | Default (derived from actuals, last 12 months unless stated) |
|---|---|---|
| Revenue, per region | `method`: `runrate`, `monthly` or `pipeline` | `runrate` |
| | `nb`: new-business ARR per average month | Average monthly NewBusinessARR, seasonality removed |
| | `monthly[12]`: new ARR per month (monthly method) | `nb × seasNB[m]`, rounded to €1k |
| | `pipe.created[12]`, `pipe.win` %, `pipe.cycle` months | Average PipelineCreatedARR; WonARR / PipelineCreatedARR lagged by the cycle; AvgSalesCycleMonths. The open deals in `demo.PipelineDeal` (named, with stage and probability) are not drivers: they are read-only inputs for the first `cycle` months |
| | `expA`, `contrA`, `churnA`: % a year | Sum of the movement / average opening ARR |
| | `note`: comment | Empty. Required when a rate moves more than 25% from its default |
| Revenue, company | `deals[]`: named deals (name, region, product, ARR, month, probability %) | Empty (the mockup shows 2 examples) |
| | `seasNB[12]`: new-business seasonality | The same months last year / their average. Editable, with "Reset to last year" and "Flat" |
| | `prodMix[3]`: new-business split by product, % | Last-12-month NewBusinessARR share |
| | `uplift`: price increase at January renewals, % | `plan.Setting` `PriceUpliftPct` (3.0) |
| | `usagePct`: usage revenue as % of subscription | 4020 / 4010 |
| | `psRate`: services billing per consultant per month | 4030 / (average Professional Services headcount × utilisation) |
| | `seasUtil[12]`: consultant utilisation seasonality | Prior-year pattern of 4030 per consultant |
| People, per department with headcount (Sales, Marketing, Customer Success, Professional Services, Research & Development, General & Administrative) | `hires[12]` | From the budget headcount path: `max(0, BudgetHC[m] − BudgetHC[m−1] + expected leavers)`, in whole people each month with the fraction carried into the next month (4.11a) |
| | `attrA`: attrition % a year | `plan.Setting` `AttritionPct` (10) |
| | `cph`: loaded monthly cost per head | Payroll account / average headcount |
| People, company | `merit`: % increase from January | `plan.Setting` `MeritPct` (4) |
| | `commission`: % of new and expansion ARR | 6020 / (NewBusiness + Expansion ARR) |
| Costs, per non-payroll account (5010, 5030, 6040, 6050, 6120, 6220, 6230, 6240) | `method`: `pctRev`, `perHead` or `fixed` | 5010 pctRev (of subscription + usage), 5030 pctRev, 6040 pctRev, 6050 perHead, 6120 perHead (R&D heads only), 6220 fixed, 6230 perHead, 6240 perHead |
| | `val`, `seas[12]` (with `py[12]` kept for the reset) | The ratio for the method; prior-year monthly pattern |
| Costs, company | `oneoffs[]`: account, month, amount, description | Empty |
| Capex | `pct`: maintenance as % of revenue; `perHire`: € per new hire; `oneoffs[]`: projects (month, amount, name) | From `demo.Capex` by category; projects empty |
| FX | `start`, `end`: EUR/USD in month 1 and month 12 (linear path); `naUsd`: % of North America revenue billed in USD; `hostUsd`: % of hosting paid in USD | Last actual rate for both; `plan.Setting` (100, 60) |

Cloud Operations has no headcount. Its accounts (5010, 5030) are non-payroll and forecast in the Costs tab.

### 4.2 Revenue and ARR (per region r, product p, month m)
```
new_r[m]   = nb_r × seasNB[m]                     (runrate)
           = monthly_r[m]                         (monthly)
           = pipeline method, two parts (m = 0 is the first forecast month, i.e. as-of + 1):
               m < cycle :  Σ open deals of region r expected to close in month m × probability   (demo.PipelineDeal)
               m ≥ cycle :  pipe.created_r[m − cycle] × win/100
new_rp[m]  = new_r[m] × prodMix[p] / Σ prodMix  (runrate and monthly; in the pipeline method the open deals
             already carry their own product, so months m < cycle use each deal's product, not prodMix)
           + Σ user-added deals (`deals[]`) with region r, product p, month m × probability, **all methods, on top**
open_rp[0] = closing ARR in the as-of month (actuals)
exp   = open × expA/1200;  con = open × contrA/1200;  churn = open × churnA/1200
upl   = open × uplift/100 × RENEWAL_SHARE if m = JAN else 0      RENEWAL_SHARE = 1/12 (engine 1.1.0, 4.10j)
close = open + new + exp + upl − con − churn;   open[m+1] = close[m]
sub_rp[m] (4010) = (open + close) / 24 × FX factor (North America only, see 4.6)
usage (4020)     = Σ sub × usagePct/100
PS (4030)        = average PS headcount × psRate × seasUtil[m]
```
In the published ARR bridge, `upl` is included in ExpansionARR (the contract has no separate price column).
Customer counts: closing customers = closing ARR / average ARR per customer in the as-of month (per region ×
product × segment, applied by the publish allocation).

### 4.3 People
```
leavers = open_hc × attrA/1200;  close_hc = open_hc + hires − leavers
cph[m] = cph × (1 + merit/100) from JAN onward
payroll account of the department = (open_hc + close_hc)/2 × cph[m]
6020 commissions = (Σ new + Σ exp) × commission/100
```

### 4.4 Non-payroll costs
```
pctRev:  val/100 × total revenue  (5010: × (subscription + usage), currency-adjusted, see 4.6)
perHead: val × average headcount  (6120: R&D average headcount only)
fixed:   val
× seas[m], then + one-offs of that account and month
```

### 4.5 Adjustments (applied after the drivers, per scenario)
- **increase / decrease:** ± amount per selected month.
  - Unit `eur`: per month, or `total` spread evenly over the selected months.
  - Unit `pct`: % of the pre-adjustment value.
- **replace:** set the month to the amount (€).
- **shift:** remove the amount (or %) from the selected months and add the total to the target month.

Each adjustment is recorded per cell (account × month), so the P&L cell detail can list it.
- **Several on one cell:** every adjustment is calculated from the driver forecast and the changes add up, so their order does not
  matter (a replace to 70 and a +10 give 80; the preview says so).
- **Replace conflict (owner decision, 4.4):** two switched-on **replace** adjustments never set the same account and month. The second
  one cannot be saved or switched on: "<account>, <month> already has a replace adjustment: edit or delete it first."
- **Validation:** at least one month; amount > 0 (except replace); a comment is required; the shift target is not one
  of the source months; the result must not be negative.
- **Scope:** an adjustment is stored with a region or department label. The engine applies it at account level, and
  the publish allocation distributes it by mix. The label is kept for display.

### 4.6 FX
- `rate[m] = start + (end − start) × m/11`. The FX factor is `rate_ref / rate[m]`, where `rate_ref` = the last
  actual rate.
- **North America subscription:** `(1 − naUsd) + naUsd × factor`.
- **ARR is not converted:** the ARR bridge stays at `rate_ref` (constant currency). A rate change moves revenue and
  hosting cost, not ARR, so the bridge closes without a currency line and ARR shows what customers did. The ARR
  tiles and the FX tab say "ARR at the last actual rate".
- **Hosting (5010):** `(1 − hostUsd) + hostUsd × factor`.
- **Outputs:** the FX effect on revenue and on hosting (actual-rate result minus constant-rate result), and EBITDA at
  constant currency.

### 4.7 Capex and cash
```
capex[m] = revenue[m] × pct/100 + hires[m] × perHire + projects in m
Billings:    subscription billed = 4010[m] + Δ deferred revenue, where deferred[m] = UPF × close ARR[m] × DEF_IDX[m]
             usage and PS billed = revenue of the month
Receipts:    (2 − DSO/30) of billings 1 month later + (DSO/30 − 1) 2 months later   DSO = measured days (4.11a); was a fixed 42/58
Suppliers:   non-payroll costs paid 85% 1 month later + 15% 2 months later (per function)
Payroll:     paid in the month
Tax:         TaxPct × max(0, EBITDA[m])
Interest:    cash[m] × InterestPct / 12
Net cash flow = receipts − payroll − suppliers − tax − capex + interest;  closing cash = opening + net
Free cash flow = net cash flow − interest
```
- **Parameters:** UPF, DEF_IDX[12], the collection and payment splits, TaxPct and InterestPct come from
  `plan.Setting`. They are derived from `demo.WorkingCapital` by the roll-forward job and are **never user inputs**.
  The Cash page shows them as read-only tags (e.g. "Customers pay after 48 days").
- Months before the window come from the last two actual months.

### 4.8 KPIs, covenants and checks
- **KPIs:** revenue (12 months), EBITDA and margin, ARR at month 12, lowest month-end cash and its month, cash at
  month 12, free cash flow (12 months) and as % of EBITDA, gross margin, headcount at month 12.
- **Covenants** (per forecast quarter that ends inside the window; limits in `plan.Setting`):
  - **Minimum LTM EBITDA (stepped)** = the last 12 months of actual + forecast EBITDA ending at the quarter end. It
    must be ≥ the minimum **for that test date**. The schedule is stored in `plan.Setting`, one row per test date
    (`Covenant.MinLtmEbitda.<yyyy-mm-dd>`), plus `Covenant.MinLtmEbitda.FlatAfter`, which applies to every test
    date after the last scheduled one. The engine reads the threshold for each quarter-end from there; nothing is
    hard-coded. (Default schedule: Dec-26 2.50M, Mar-27 2.75M, Jun-27 3.00M, Sep-27 3.35M, then flat 3.35M.)
  - Minimum liquidity = the lowest month-end cash in the quarter. It must be ≥ the limit.
  - Net leverage = net debt / LTM EBITDA. The company holds net cash, so it is negative and passes.
  - **Worst case** = for each quarter, the worst value across all scenarios.
- **Anomaly:** a forecast month's revenue falls outside the statistical 80% band of the selected baseline method.
- **Statistics gap:** (driver revenue − statistical revenue) / statistical revenue over 12 months; flagged above 3%.
- **Overlap:** two active adjustments change the same account in the same month (the target month of a shift counts).

### 4.9 Publish payload (sent to `plan.usp_PublishVersion`)
```json
{
  "versionId": 123, "asOf": "2026-10-31", "engineVersion": "1.1.0", "forecastCase": "Base",
  "months": ["2026-11-30", "...12 month-ends"],
  "pnl": [{"accountCode": "4010", "region": "EMEA", "product": "Core Platform", "department": null, "amounts": [12 numbers]}],
  "arr": [{"region": "EMEA", "product": "Core Platform", "open": [], "newBusiness": [], "expansion": [], "contraction": [], "churn": [], "close": []}],
  "headcount": [{"department": "Sales", "close": []}],
  "cash": {"opening": [], "ebitda": [], "cashTaxes": [], "interest": [], "workingCapital": [], "operatingCashFlow": [], "capex": [], "freeCashFlow": [], "closing": []},
  "steps": {"Naive": {"Revenue": [], "EBITDA": []}, "Statistical": {}, "DriversOnly": {}, "Final": {}},
  "totals": {"revenue": 0, "ebitda": 0, "closingArr": 0, "closingCash": 0}
}
```
- `null` dimensions are allocated by the procedure using the last-12-month actual mix.
- **The Naive benchmark** (`steps.Naive`) is the **last actual month repeated** for all 12 months (a random walk), for
  Revenue, EBITDA and ARR alike: the value of the as-of month. ARR is the closing ARR of the as-of month. It is the same
  definition on every page, in `plan.PublishedStepValue` and in forecast value added. **Seasonal naive** (same month last
  year) is **not** the benchmark; it is only one candidate model on the Baseline page (section 5.2).
- The procedure's returned totals must equal `totals` within €1, or the publish fails with a clear message.

## 5. Pages

Each page lists its **elements**, **functions** (what each control does) and **edge cases**. Labels and tooltip
texts are as in the mockup unless stated.

### 5.1 Home
**Purpose:** "what does the next 12 months look like, and what needs my attention?"

- **Header row** (one line):
  - left, "Next 12 months · <first month> – <last month>" with a subtitle naming the scenario and "changes shown
    against the last published forecast (<name>)";
  - right, "N of 7 steps done", a progress bar and **Continue: <step>**.
- **6 KPI tiles:**
  1. Revenue (vs the last published, %);
  2. EBITDA (margin, € change);
  3. ARR at the last month (€ change);
  4. **Lowest cash point**, with "in <month>" and the (?) "The lowest month-end cash balance in the next 12 months,
     and the month it happens…";
  5. Cash at the last month;
  6. **Free cash flow**: 12 months, as % of EBITDA, with a (?). It is titled **Cash burn** in red if negative.

  Colours follow favourability.
- **Big chart:**
  - metric switch (Revenue / ARR / EBITDA / Cash balance);
  - **growth chips** +1M / +3M / +6M / +12M, each showing the € and % change vs the last actual month (for
    balances, vs the last actual balance), with a (?);
  - 12 actual months (solid) + 12 forecast months (dashed) with a shaded forecast area;
  - Budget (thin grey) and the last published (dotted purple);
  - both axes labelled; data labels at quarter ends;
  - tooltip with all series.
- **Quarter table** (as built: the fiscal-year view "FY26 actual vs FY27 outlook", section 11 item 15; the text below is the original spec):
- **Last 4 quarters vs next 4 quarters** table:
  - rows: revenue, gross margin, EBITDA, EBITDA margin, ARR at quarter end, headcount at quarter end, cash at quarter
    end;
  - 4 actual quarters (shaded) and 4 forecast quarters, then a "Next 4Q vs last 4Q" column (% for flows, pp for
    margins, end vs end for balances).
- **Needs attention** list (section 4.8 rules, recalculated after every change):
  - each item has a coloured dot (red = covenant breach, amber = review, blue = info), a sentence and a click target;
  - amber items have **Acknowledge**, which opens an inline comment box (required) and **Save**;
  - acknowledged items disappear from the list and are listed on Publish; from 4.2b a line under the list also shows them (section 11, item 23);
  - with no items: "Nothing needs attention."

  | Item | Trigger | Click goes to |
  |---|---|---|
  | Actuals miss | The latest actual month's subscription revenue in any region differs > 3% from what the last official version forecast for that month | P&L |
  | Anomaly | Section 4.8 | P&L, with that cell's detail open |
  | Covenant breach | Any scenario breaks a covenant | Cash, with that scenario selected |
  | Unusual driver | A retention rate > 25% away from its default, with no comment | Drivers → Revenue → that region |
  | Statistics gap | > 3% | Baseline |
  | Overlap | Section 4.8 | Adjustments |
  | Baseline fallback | The nightly run used a fallback method for N series | Baseline |
- **Footer:** "Power BI refreshes at 08:00, 10:00, 12:00, 14:00, 16:00, 18:00, 20:00 and 23:00 CET. Published
  versions appear after the next refresh." The times come from settings.

### 5.2 Baseline
**Purpose:** a neutral statistical forecast that human judgement is measured against.

- **Header:** "Statistical baseline" (?), "Step 1 of 7", a **series picker**, "Last run <date time> · 14 series" and
  **Show run log** (a list of series, the chosen method and fallbacks).
  - The 14 series (since 4.10e1, they follow the drivers): subscription revenue by region (4), usage and professional-services revenue company-wide (2), and the 8 non-payroll cost accounts company-wide (8). Payroll has no statistics (it follows the hiring plan).
  - The mockup's "Re-run" button is replaced by the run log: the statistics run nightly in a job, not on request.
- **Chart "What does statistics expect?"** (?):
  - 24 months of history (solid, light area) with the last 6 months shaded as "Test period";
  - each method's 6-month blind backtest and 12-month forecast as coloured lines;
  - the selected method is bold, with its 80% band widening over time;
  - **method chips** toggle each line on or off.
- **Summary sentence** below the chart, generated by code, not AI:
  - "<Method> expects <series> to move from <x> a month today to <y> by <month> (<%>). 80% chance it lands between
    <lo> and <hi>. In the 6-month test it missed reality by <WAPE>% on average, a <n>% smaller error than repeating
    the last actual month (the Naive benchmark)."
- **"Which method predicts best?"** (?): rows for Exponential smoothing (AutoETS), Ensemble, Theta, ARIMA
  (AutoARIMA) and Same as last year (seasonal naive, tagged "Candidate": a model to pick, not the Naive benchmark of the forecast value added). Each row has:
  - a radio button and a plain-English description;
  - a WAPE bar and %, and the bias text ("tends to forecast too high", +x%);
  - MASE as "0.38× · 62% smaller error", relative to the Naive benchmark (repeating the last actual month);
  - tags "Most accurate" and "Fallback on N series".

  Clicking a row selects that method **for this series in this draft**. The best method is the default.
- **"Does it agree with the business view?"** (?): **follows the series picked at the top** (since 4.10e2). Bars for
  Statistics and Business drivers (the 12-month total of that series, for the scenario shown), a gap tag (green ≤ 3%,
  amber > 3%), the conclusion said plainly at the top, and, when the two differ by more than 3%, the one driver that would
  have to change, with a button that opens it in Drivers. See "4.10e2 as built".
  - **Change vs mockup:** the select "Final forecast uses" is dropped, and so is the later "Align drivers to statistics"
    button (removed in 4.10e2: the visitor changes the driver himself). The final forecast stays driver-based, so the
    ARR bridge stays consistent.
- **Edge cases:**
  - a series with fewer than 24 months uses the methods that fit, and is tagged;
  - no model run yet: "Baseline will be available after tonight's run" (the job also runs on deploy).

### 5.3 Drivers
- **Header:** "Drivers" (?), "Step 2 of 7 · <scenario> scenario", tabs **Revenue · People · Costs · Capex · FX**, and
  **Reset all to last 12 months**.
- **KPI strip** under the header: revenue, EBITDA, ARR end and cash end, each with "± vs default drivers".
- **Each tab** has an inputs card (left or top) and a **"What this produces"** table: 12 months plus a 12-month total
  column, in € thousands.
- **Inputs:**
  - Every input updates the results by itself (debounced `POST /calculate`). Target (owner wording, 2026-12-10): request p95 < 300 ms (met); change to numbers on screen ~0.3–0.5 s (p95).
  - Invalid input shows a red border and keeps the last valid result.
  - The grey reference value next to an input is the default (last 12 months).

**Revenue tab:**
- **Region selector:** EMEA, North America, APAC, LATAM, and **All regions** (a summary table).
- **"New business"** card (?) with a method switch:
  - **Run-rate × seasonality:** one input "New ARR signed per month (€k)".
  - **Monthly entry:** 12 inputs.
  - **From pipeline:** 12 "Qualified pipeline created (€k)" inputs, "Win rate %", "Sales cycle (months)", a
    read-only **Open deals** table (the named deals from the database: name, product, stage, ARR, expected close
    month, probability %), and a **Named deals** table (name, product, ARR, month, probability %, delete) with
    **Add deal**. Only deals of the selected region are shown.
    - Months up to as-of + cycle use the open deals (ARR × probability). Later months use created × win rate,
      lagged by the cycle.
    - Deals the user adds come on top of either part. The "created" input of a month only reaches the forecast
      `cycle` months later, so the last `cycle` inputs fall outside the window.
- **"Retention"** card (?): Expansion, Contraction and Churn (% a year), each with its last-12-month value in grey,
  plus **Comment on these assumptions** (placeholder "Needed if a rate moves >25% from history").
- **"All regions"** card: Price increase at January renewals (%), Usage revenue (% of subscription), Services billing
  per consultant a month (€), New business split by product (3 inputs that must add up to 100, with a warning
  otherwise).
- **Seasonality row:** 12 small inputs for new-business seasonality, **Reset to last year** and **Flat**. 1.00 is an
  average month.
- **Output table:** the selected region's ARR bridge (opening, new business, expansion, price increase, contraction,
  churn, closing), subscription revenue by product, usage, professional services, total revenue; then company
  EBITDA and closing cash.

**People tab:**
- Hiring plan grid (department × 12 months; integer steppers, 0–20) (?).
- Per department: attrition % and cost per head (€/month).
- Company: Merit increase in January (%), Sales commission (% of new and expansion ARR).
- Output: headcount at month end per department and in total, hires, leavers, average cost per head, payroll per
  account, total payroll.

**Costs tab:**
- A list of the 8 non-payroll accounts grouped by function, each showing its method and value. Payroll accounts are
  listed read-only with "from People".
- Clicking an account opens its editor: method (% of revenue / per employee / fixed per month), value, a seasonality
  row with Reset to last year and Flat.
- **One-off items:** account, month, amount and "What is it for?", with **Add** and delete.
- Output: costs by function → account, plus a by-type block (payroll / non-payroll).

**Capex tab:**
- Inputs: Maintenance capex (% of revenue), Equipment per new hire (€), **Projects** (month, amount, name; Add,
  delete). The (?) explains that capex does not reduce EBITDA but does reduce cash.
- Output: capex by category, EBITDA, free cash flow, closing cash.

**FX tab:**
- Inputs: EUR/USD in the first and last forecast month, North America revenue billed in USD (%), Hosting cost paid in
  USD (%), with the (?) about the direction of rates.
- Output: rate path, North America revenue in USD and EUR, FX effect on revenue, FX effect on hosting, EBITDA at
  constant currency.

**Edge cases:**
- product split ≠ 100: normalise and warn;
- a pipeline cycle of 12 months or more: every month of the window uses the open deals, and the created × win part is not used;
- a negative closing ARR: clamp to 0 and flag;
- headcount below 0: clamp to 0.

### 5.4 Adjustments
**List:**
- One row per adjustment:
  - an on/off toggle and a short summary, e.g. "6040 Marketing Programs · −5% · Jan 27 – Mar 27 · All regions";
  - the reason, a source tag (Manual / AI), its EBITDA effect, and edit and delete;
  - **overlap** rows are highlighted, with a note.
- A totals line shows the EBITDA effect of all active adjustments.
- New drafts start with no adjustments. The mockup's 5 examples are demo seeds for the official sample versions only.

**Add adjustment:** a 5-step form, each step clearly numbered:
1. **What:** revenue or cost → for cost: cost type (all / payroll / non-payroll) → function → **account** (the list
   is filtered by the earlier choices; DB names `<code> <name>`).
2. **Where:** all regions or one region (revenue); all departments or one department (cost).
3. **When:** a range (from–to) or **Pick months** (toggle chips for the 12 months).
4. **How:** increase / decrease / shift timing / replace. Then: unit € or %; per month or total (for € increase or
   decrease); target month (for shift).
5. **Why:** a required comment.

- **Live preview:**
  - the account's 12 months before and after (two rows plus the difference);
  - the EBITDA effect;
  - the validation message, if any.
- **Add** saves the adjustment; **Cancel** closes the form.

### 5.5 Scenarios
- **Scenario cards:**
  - Base;
  - Upside: new business ×1.15, churn ×0.85, expansion ×1.1;
  - Downside: new business ×0.70, churn ×1.6, expansion ×0.8, EUR/USD end 1.20;
  - AI scenarios.

  Each card shows its key changes and its revenue, EBITDA and lowest cash. The preset multipliers are fixed in the engine's code (owner decision, 4.5).
- **AI scenario generator** (section 6.1):
  - a text box "Describe a scenario in plain English" (max 500 characters) and **Generate**;
  - the result card lists the proposed changes (driver, from → to, reason) and optional adjustments, with the
    computed effect;
  - **Apply as new scenario** adds "AI scenario N", which then appears everywhere; **Discard** drops it.
- **Chart of all scenarios:** metric switch (Revenue / ARR / EBITDA / Cash). It shows actuals, every scenario,
  Budget and the last published, with labels at quarter ends.
- **Compare, next 12 months:** a table with one column per scenario plus Budget and Last published. Rows:
  - revenue, gross margin %, EBITDA, EBITDA %, ARR end;
  - lowest cash (with month), cash end, free cash flow, headcount end;
  - costs by function (COGS, S&M, R&D, G&A) and by type (payroll, non-payroll);
  - covenant status.
- **EBITDA bridge:** **From** and **To** selectors (any scenario, Budget or Last published). The waterfall runs:
  From EBITDA → subscription → usage → professional services → payroll → non-payroll by function → To EBITDA.
  - It has a one-sentence summary (AI, verified; section 6.2).
  - If AI is unavailable, a code-generated sentence is shown instead.

### 5.6 Cash
- **Scenario switch:** Base / Upside / Downside / AI scenarios.
- **KPIs:** cash today (last actual), lowest cash point and month, cash at the end, free cash flow, cash conversion
  (FCF / EBITDA), headroom over minimum liquidity (owner decision, 4.6: as the covenant test, cash only).
- **Derived assumptions** (read-only tags, with a (?) saying they come from the last 12 months of actuals): customers
  pay after N days; suppliers paid after N days; N% billed annually upfront; tax N% of positive EBITDA; interest N% on
  cash. **Edit capex →** links to Drivers → Capex.
- **Cash balance chart:** month-end cash for each scenario, plus a dashed line at the minimum-liquidity limit.
- **"Where the cash comes from and goes, next 12 months":** a waterfall from opening cash → receipts by stream
  (subscription, usage, PS) → payroll → suppliers by function → tax → capex → interest → closing cash.
- **Monthly cash flow table:**
  - opening cash;
  - **Receipts:** subscription, usage, professional services, total;
  - **Payments:** payroll; suppliers COGS, S&M, R&D, G&A; tax; capex; total;
  - interest; net cash flow; closing cash; free cash flow.
- **Covenants per quarter** table, with switches Base / Upside / Downside / **Worst case**:
  - columns per forecast quarter;
  - rows: **Minimum LTM EBITDA (stepped)** vs the limit of that quarter, minimum liquidity vs limit, net leverage vs limit;
  - each value shows a pass or breach tag.

  The (?) explains the €5M revolving facility, quarterly testing, LTM EBITDA and net cash.

### 5.7 P&L
- **Controls:**
  - view **Function / Cost type**;
  - **Compare with** (Budget / Last published / another scenario / none);
  - **Export** menu: Excel (.xlsx) with the same grouping, or CSV;
  - a (?) explaining folding, drilling and cell detail.
- **Two views, never mixed (4.11c).** The line under the title always says which one is on screen and what it is compared with.
  - **Fiscal year FY27 · vs Budget** (when *Compare with* is the Budget, the default): the columns are the 12 months of the fiscal year that holds the first forecast month, October to September: the actual months so far, then the forecast months (marked), then **Outlook FY27**, **Budget FY27**, **Var** and **%**. "Fiscal year FY27: 2 actual + 10 forecast months vs Budget FY27". The forecast months after September belong to the next fiscal year and are not in this view.
  - **Next 12 months · Dec 26 – Nov 27 · vs FC Dec-26 / Upside / Downside / nothing** (any other *Compare with*): the 12 actual months, the 12 forecast months, **Forecast 12m** and the variance, as before.
  - The view follows *Compare with*; there is no separate switch. The Board commentary and the Export follow the same view. If the Budget has no figure for a month of the fiscal year, the page says so and shows the next 12 months without a comparison. A visitor who arrives from a flagged forecast month lands on the next 12 months (the month may lie after the fiscal year).
- **Columns:**
  - the actual months (shaded) + the forecast months of the view, grouped into fiscal quarters and the two sides (as built: section 11 item 18);
  - a **− / +** button above each quarter and side folds it into one total column, like Excel grouping;
  - the compare columns appear at the end.
- **Rows:**
  - **Function view:** Revenue → Subscription (→ Core Platform, Analytics Suite, Automation Add-ons), Usage and
    overage, Professional services; Cost of goods sold → accounts; Gross profit; Gross margin %; Operating expenses →
    S&M / R&D / G&A → accounts; EBITDA; EBITDA margin %.
  - **Cost type view:** costs grouped as Payroll → accounts and Non-payroll → accounts.
  - Row arrows expand and collapse.
- **Anomaly dots** on forecast cells (section 4.8).
- **Cell detail panel:** clicking a forecast number opens a side panel with tabs:
  - **What it is made of:** the formula with the actual inputs, e.g. "Avg headcount 31.5 × €9,620 = €303K";
  - **Adjustments:** the list touching this cell;
  - **History:** the same month last year, the last actual month, the statistical band.
- **AI commentary** card (section 6.2): 3–5 bullet points on the selected scenario vs the compare version, with
  **Regenerate** and **Copy**.
- **Excel export** (built on the server with openpyxl):
  - the same rows and columns;
  - row outline levels for the drill-down, and column groups for fiscal quarters (as built: section 11 item 18; a side folded on screen is hidden);
  - frozen header rows and the label column; number formats in € thousands;
  - a "Notes" sheet listing the version, scenario, as-of month, adjustments and the synthetic-data disclosure.

### 5.8 Publish
- **Checks before publishing:** each row has a status (pass / warning / fail), a sentence and **Review** (go there).
  - Pass is required for: the version has a name; every adjustment has a comment; every driver moved > 25% has a
    comment; the payload validates (ARR bridge closes, cash rolls forward).
  - Warnings (amber notes and covenant breaches) need an acknowledgement comment. Their comments are listed here.
- **Workflow:** **Submit** → **Approve as CFO** → **Publish**. The visitor plays all roles, and each step stores a
  timestamp. The status in the top bar follows it (Draft → Submitted → Approved → Published).
- **Publish dialog:**
  - the name (default `FC <Mon-YY of the first forecast month>`, so as-of Sep-26 gives `FC Oct-26`; made unique with a short suffix for visitors);
  - the scenario to publish;
  - a comment (optional, max 200 characters, filtered);
  - an optional nickname (max 20 characters, filtered).
  - It warns: "This version will be visible to all visitors in Power BI."
  - **Cancel** / **Publish**.
- **After publishing:**
  - a success card: "Published. Visible in Power BI after the next refresh at <time> CET", with **Open Power BI**
    (the public report link);
  - the draft becomes read-only; **Start again with…** starts the next draft.
- **Limits:** 3 publishes per session per day. Above that, a message explains the limit.
- **Version history** table:
  - official versions and the visitor's own versions: name, as-of, published at, case, revenue, EBITDA, ARR end,
    cash end;
  - **Compare** opens a side-by-side comparison with the current draft.
- **Forecast value added** (?): a waterfall for the latest official version with at least 3 months now actual. It
  shows the average error (WAPE) of Naive → Statistical → Drivers only → Final.
  - Each step is green if it reduced the error and red if it made it worse.
  - The text "Did each step make the forecast more accurate?" is as in the mockup.

## 6. AI features ("code calculates, AI explains")

All AI calls go through one server module, `api/app/ai_client.py`, using the Anthropic Python SDK:
- default model `claude-sonnet-5-5` (**owner decision 2026-12-11**; was Opus), configurable per feature with the setting
  `AI_MODEL_<FEATURE>`; a model without a price in `app/ai_models.py` keeps the feature off;
- structured JSON output (a Pydantic schema; `messages.create`, so tokens are logged even when the answer is unusable),
  refusal handling (template text, no second model), and prompt caching of the fixed system prompt;
- **no tools and no web access**;
- visitor text is passed as clearly delimited data and never as instructions;
- load the `claude-api` skill before writing this module.

### 6.1 Scenario generator (Scenarios)
**As built (4.8, `app/ai_scenario.py`).**
- **Input:** the visitor's description (at most 500 characters, the same text filter as publishing), plus a compact list
  of the current Base drivers with the allowed ranges and the months of each fiscal quarter.
- **Output schema:** `{question:{text, answers:[{label, says}]}, changes:[{driver, where, op, value, months, reason}],
  oneoffs:[{kind, where, product, month, amount, probability, reason}], assumptions, notDone}` (`question` is empty unless the
  description is ambiguous, see 4.10g2). The AI says what was asked for (`set`, `add` or `multiply`);
  **the code does the arithmetic**.
- **Server checks:**
  - every driver is on an allowlist and every place (region, department, cost account) exists;
  - every resulting value is within its range (e.g. churn 0–60%, FX 0.8–1.5, multipliers 0.3–3); nothing is moved
    into a range, it is left out;
  - at most 10 changes and 5 one-off items.

  Anything invalid is dropped and listed under "Left out" with the reason.
- **One-off costs, capex projects and deals are drivers of the AI scenario only** (owner decision 2026-12-11). They are
  not management adjustments, which would apply to every scenario.
- The effect (revenue, EBITDA, ARR, lowest cash, cash) is computed by the engine. A reason written by the AI is shown
  only if every number in it is one the visitor typed and its direction words agree with the change; otherwise the
  change is shown without it.
- Notes on how the request was read are shown only when something was applied, and never about what was left out.
- "Apply as new scenario" adds `AI scenario N` (up to 5, each removable on its card) as a copy of Base with the changes.
  It does not follow later Base changes. It appears everywhere scenarios do and can be published like any other.

### 6.2 Commentary (P&L) and the bridge summary (Scenarios)
- **Input:** a table of computed numbers (the variance by line and the top drivers), already rounded as displayed.
- **Output:** 3–5 bullets (or 1 sentence for the bridge).
- **As built (4.8, `app/commentary.py`):** the facts and the code's own text are made together from the figures the page
  shows, so the code's text passes the same checker (tested on 300 random cases). All amounts are in € thousands. The
  commentary covers revenue, EBITDA, the margins, the three revenue streams, payroll, non-payroll and the largest
  non-payroll accounts, over the months both versions have. Claude gets only these facts: no visitor text, and no name
  of a scenario other than the ones the app gives.
- **Number verifier (`app/ai_verify.py`):**
  1. Extract every number from the text (€, %, pp, months, counts).
  2. Each one must match a figure of a fact the sentence cites, written the same way; months and years must be ones that
     were given; amounts written in words are refused; one euro style per sentence.
  3. **Direction words (owner, 2026-12-11):** higher/lower, up/down, more/less, adds/takes away, increase/decrease and the
     like must match the sign of the change they speak about (words about the effect on profit match the effect, so
     higher payroll "takes away"). A negated direction is refused. It errs on the side of refusing.
  4. If anything fails, ask once more.
  5. If it fails again, show the code-generated template text, and log the event.

### 6.3 Not AI
Baseline sentences, Needs attention texts and Publish checks are deterministic templates. Nothing that blocks a
workflow depends on AI.

### 6.4 Limits and cost control
- Per session: 10 AI runs per hour (shown in the top bar). Per network (a salted hash): 20 a day.
- Global, in `plan.Setting` (**owner decision 2026-12-11**; V020): `AiDailyCap` = 60 runs a day and `AiDailyBudgetUsd`
  = 0.60. Before each call its worst possible cost is reserved, so a 31-day month is at most $18.60. At least 15 runs
  fit in a day whatever visitors ask; about 50 are typical. Above a cap, AI buttons show "AI is resting for today", and
  template text is used. Either setting at 0 switches the AI off.
- AI runs only when a visitor clicks; pages show code-written text by default.
- Every call is logged in `app.AiUsage` and as one log line (model, tokens, estimated cost), never the text or the key.
- The Anthropic workspace spend limit is the final safety net (DEPLOYMENT.md).

## 7. API (FastAPI, prefix `/api/forecast`)

Types are generated for the frontend from the OpenAPI schema.

| Method and path | Purpose |
|---|---|
| `GET /health` | Liveness, also used to wake the app. Returns the engine version. **Deviation (milestone 4.0, owner decision 2026-12-03): it does not read the database and does not return the as-of month**, so a database problem never makes Azure restart the app and never counts as "not awake". The as-of month is in `GET /bootstrap`, and the smoke test checks it there |
| `POST /session` | Body: Turnstile token. Creates an anonymous session and returns a session token; the browser stores it and sends `Authorization: Bearer` |
| `GET /bootstrap` | Section 3 data |
| `GET /drafts/current`, `PUT /drafts/current` | Load or autosave the draft (drivers per scenario, adjustments, acknowledgements, chosen baseline methods) |
| `POST /drafts` | "Start again with…" (`source`: `defaults`, `official` = the latest official version, `mine` = the visitor's own published one, `saved` + `savedId` = a copy of one of the visitor's saved drafts) |
| `GET /drafts/saved`, `POST /drafts/saved`, `DELETE /drafts/saved/{id}` | The visitor's saved drafts (4.9): list with `limit`, `unsaved` (the working draft has changes that exist nowhere else) and `fromSaved`; keep a copy of the working draft under a name (`replace: true` overwrites a saved draft of that name); delete one. `available: false` and 503 `saved_unavailable` until the database has migration V021 |
| `GET /publish?scenario=` | The Publish page: status, checks for that scenario, publishes left, the published version read back from `rpt`. Reads only |
| `GET /view/{official\|mine}` | A published version shown read-only (4.9b): its stored inputs (moved to today's months), the scenario it was published as, the four totals recalculated with today's engine and the stored ones read from `rpt`, `matches` (within €1) and the sentence for the view bar. 404 `nothing_published`; 409 `view_unavailable` when the inputs were stored by the earlier sample engine. Reads only |
| `POST /calculate` | Body: draft state. Returns, for all scenarios: KPIs, Home series, covenants, notes. For the selected scenario: full P&L, ARR bridge, people, cash, capex, FX, cell detail. Target p95 < 300 ms when warm |
| `POST /adjustments/preview` | Before/after for the form preview |
| `POST /scenarios` | Body: draft state, `fromId`, `toId`. Cards, the two compare views (next 12 months, same months for all) with covenant status, and the EBITDA bridge. It saves nothing |
| `POST /cash` | Body: draft state. For the selected scenario: KPIs, derived-assumption tags, monthly cash flow, waterfall; covenant tests of every scenario and the worst case. It saves nothing |
| `GET /baseline?series=` | Model-run results: the list of series and one series in full (default: the first revenue series). **As built in 4.2b: one route instead of `/baseline/series` and `/baseline/{seriesKey}`** |
| `POST /baseline/compare` | Body: draft state plus `series`. One baseline series against the drivers behind it for the selected scenario (4.10e2): statistics with the 80% range, what the drivers give, the gap, the verdict and the one driver that would have to change. It changes nothing. (`/baseline/align` was removed in 4.10e2.) |
| `GET /ai/status` | Whether the AI can be used, and the visitor's runs left this hour (4.8). It calls no AI and counts nothing |
| `POST /ai/scenario` | Body: draft state and `text`. A proposal: the changes, what was left out, the effect and the drivers the page would add (section 6.1). It saves nothing. When the AI cannot be used it answers 200 with a `status` and a plain sentence |
| `POST /ai/commentary`, `POST /ai/bridge-summary` | Bodies as for `/pl` and `/scenarios`. Claude's lines when they pass the checks, otherwise the code's own with a `status` and a plain sentence (section 6.2). They save nothing. `/pl` itself carries the code's commentary |
| `POST /versions/{id}/submit`, `/approve`, `/publish` | Workflow; publish calls `plan.usp_PublishVersion` |
| `GET /versions`, `GET /versions/{id}` | History, compare |
| `GET /export/pl.xlsx`, `GET /export/pl.csv` | Exports |
| `GET /accuracy` | Forecast value added data |

Errors return `{code, message, errorId}` with plain-English messages. Rate limits return 429 with "try again in N
minutes".

## 8. Jobs (`apps/forecast-studio/jobs/`, Container Apps Jobs)

| Job | Schedule (CET) | What it does |
|---|---|---|
| `baseline` | daily 04:00 UTC (05:00 CET; **as built in 4.2a, was 02:00 CET**, see section 11 item 19), and once after each deploy | Fits AutoETS, AutoARIMA, Theta, seasonal naive and an ensemble on the 14 driver-level series (44 until 4.10e1) (all months of history, at most 36, 12-month season); 6-month backtest; WAPE, MASE, bias; picks the best; writes `plan.ModelRun`. Uses statsforecast. The API image does **not** include statsforecast, so it stays small and starts fast. **A night with unchanged actuals writes nothing** (section 10, 4.2a notes) |
| `job-official` (`python -m app.official_job`, in the API image) | daily 05:00 UTC, after the roll-forward (1st, 03:00) and the baseline job (04:00) | Publishes "FC <Mon-YY of the first forecast month>" with default drivers and best baselines (IsOfficial = 1), which feeds forecast value added. It does so once per month and only after the roll-forward (section 10, 4.7 notes). Every run then brings the system cases in `demo` (Base, Upside, Downside, read by Power BI) in line with the engine, as a step of its own that never blocks or undoes the publish (5.0) |
| (roll-forward, cleanup) | see DATA_PLATFORM.md milestone 1.4 | Shared with the database jobs |

## 9. Non-functional requirements
- **Performance:**
  - first data visible < 3 s when warm, < 20 s from a cold start;
  - recalculation < 300 ms p95 when warm;
  - frontend bundle < 600 KB gzipped (lazy-load ECharts per page).
- **Reliability:** autosave never loses more than the last 2 seconds of edits. Publish is all-or-nothing (one
  database transaction).
- **Security:** see ARCHITECTURE.md, section 6. Input is validated on the server with Pydantic. SQL is always
  parameterised. Only the frontend origin is allowed by CORS.
- **Observability:** Application Insights traces for each request; an error id shown to the user; the AI cost per
  feature in `app.AiUsage`.
- **Testing:**
  - engine unit tests (bridge closes, cash rolls forward, adjustments, FX, covenants);
  - a golden test against the mockup engine;
  - API tests on a test database;
  - Playwright end-to-end tests for the main path (open → change a driver → add an adjustment → publish): section 10,
    "4.8 end-to-end test, as built".

## 10. Milestones (Phase 4)

Each milestone has a branch and a pull request, and is **deployed to Azure on merge** (from 4.0). The owner
click-tests it on the live URL; Claude (chat) tests it against ACCEPTANCE.md.

**Prompt pattern:**
```
Read CLAUDE.md, docs/PROGRESS.md, docs/FORECAST_STUDIO.md (milestone 4.X) and the other docs it lists.
Do milestone 4.X. Show me your plan first. Run all tests. Update PROGRESS.md, commit on a branch, push,
open a pull request.
```

| # | Milestone | Scope | Done when |
|---|---|---|---|
| 4.0 | Walking skeleton | `api` (FastAPI, `/health`, a minimal `/bootstrap` returning the as-of month and last actual revenue from Azure SQL through the managed identity); `web` (Vite + React page showing it, served at `/forecast/`); Dockerfile; GitHub Actions build → GHCR → Container App, and web → Static Web Apps; smoke test after deploy | FS-00 |
| 4.1 | Engine, shell, Home, P&L | Python engine with drivers derived from the database (section 4); golden test vs the mockup engine (run the mockup's JS in Node with fixed inputs, save a fixture, the Python result must match within €1); `/calculate`; session + Turnstile; app shell (rail, top bar, popover, tooltips, banner, cold-start states); Home; P&L including the Excel export; autosave; **per-session rate limits, and then revisit `ca-forecast-api`'s maximum replicas (1 since 4.0, owner decision: public endpoint) together with them** | FS-01 to FS-12 |
| 4.2 | Baseline | Baseline job (statsforecast) and its image; `plan.ModelRun`; Baseline page; anomalies and statistics-gap notes | FS-13 to FS-17 |
| 4.3 | Drivers | All 5 tabs with outputs, seasonality editors, deals, one-offs, projects, reset; unusual-driver notes | FS-18 to FS-26 |
| 4.4 | Adjustments | List, 5-step form, preview, validation, overlaps, cell-detail integration | FS-27 to FS-31 |
| 4.5 | Scenarios | Presets, cards, all-scenarios chart, compare table, From/To bridge with code-generated sentences (AI comes in 4.8) | FS-32 to FS-35 |
| 4.6 | Cash and covenants | Cash page, covenant table including worst case, covenant notes | FS-36 to FS-40 |
| 4.7 | Publish end-to-end | Checks, workflow, dialog, limits, `usp_PublishVersion` call, history, compare, forecast value added; official-version job; **end-to-end: publish → refresh Power BI → the version is visible on "Forecast Versions"** | FS-41 to FS-47 |
| 4.8 | AI features | Scenario generator, commentary, bridge summary, verifier, limits, AI usage logging; Playwright end-to-end suite | FS-48 to FS-53 |

### Milestone 4.1a as built: where the code differs from the text above (owner-visible notes)
- **Cost per head default.** The default cost per head of a department is the **current rate** (last actual month), not the 12-month average, so a recent merit round does not understate the forecast.
- **Utilisation** is folded into the seasonality of utilisation (`seasUtil`): the default driver set has no separate utilisation field.
- **Presets** (upside 1.15 / 0.85 / 1.1, downside 0.70 / 1.6 / 0.8 with the dollar at 1.20) are code constants in `engine/calculate.py` until the Scenarios page (4.5) makes them editable.
- **Session token = session id** (a random uuid4 stored in `app.Session`); the token is not signed, because the server looks every token up.
- **`/bootstrap` stays open** (no session) in 4.1a, with a per-address limit; it only returns the as-of month and one revenue number.
- **`GET /drivers/default`** (new, needs a session) returns the default drivers derived from the database; `/calculate` with `drivers: null` uses them.
- **Open pipeline deals** (`demo.PipelineDeal`) are used by the **pipeline method only**, for the months before the sales cycle has passed; deals added by the user come on top of every method (section 4.2). *(Corrected in 4.3a: this line said "every method"; the engine and section 4.2 were always as written here.)*
- **Covenants** use the stepped schedule of `plan.Setting` (`Covenant.MinLtmEbitda.<date>` and `...FlatAfter`).

### Milestone 4.1b as built: where the code differs from the text above (owner-visible notes)
- **`GET /context` instead of one big `/bootstrap`.** After the session starts, the app reads one `GET /context` (as-of month, timeline, dimensions, default drivers, scenario results, the Needs-attention input) and caches it on the server for 10 minutes. `/bootstrap` stays as in 4.0.
- **Drafts without a migration.** One `plan.ForecastVersion` row with status Draft per session; drivers go to `plan.DriverSet` (`base`, `up`, `down`, custom ids), adjustments to `plan.Adjustment`, acknowledgements to `plan.Acknowledgement`. Page state (selected scenario, view, folds, tour progress) is one reserved `plan.DriverSet` row named `_ui`. The app has no DELETE right, so "start over" saves an empty draft state; adjustment ids are renumbered 1..n on every save.
- **Autosave** is a 1 second debounce (`PUT /drafts/current`); the top bar shows Saving / Saved / Not saved. An export first flushes the pending save.
- **P&L table is built once** (`plview.build_pl`) and used by the screen (`POST /pl`), the Excel file (`GET /export/pl.xlsx`) and the CSV (`GET /export/pl.csv`), so the values cannot differ. `/pl` and `/calculate` share the rate limit `calc:{session}`; exports have `export:{session}`.
- **Needs attention** has seven rules (actuals miss, anomaly, covenant breach, unusual driver, statistics gap, overlap, baseline fallback). **Four fire live in 4.1b** (actuals miss, covenant breach, unusual driver, overlap). The three statistical rules (anomaly, statistics gap, baseline fallback) are proved on fixtures and fire live when the baseline job writes `plan.ModelRun` in 4.2 (`load_model_run` returns nothing until then). Acknowledging with a comment is 4.3 (FS-26).
- **Content-Security-Policy** is sent by Static Web Apps (`apps/landing/staticwebapp.config.json`) with one value per directive: `default-src 'self'; script-src 'self' https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; connect-src 'self' <forecast API host>; img-src 'self' data:; font-src 'self'; style-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'`. The app has no inline script or style block; the chart tooltip uses classes.
- **Navigation fallback** rewrites `/forecast/*` (pages, not files) to `/forecast/index.html`, so a deep link such as `/forecast/pl` loads. Limit: an unknown address outside `/forecast/` is also answered with the app (Static Web Apps' fallback rule cannot exclude it).
- **Landing pre-warm.** The landing page loads `prewarm.js`, which sends one request to `/health` so a sleeping API starts while the visitor reads. **Start-up warm-up:** the API reads the data context in a background thread at start (about 0.25 s on a local database).


### Milestone 4.2a as built: the baseline job and its data (owner-visible notes)
- **Where.** `apps/forecast-studio/jobs/baseline/` (`baseline_job.py` the run, `baselinelib.py` the rules with no library and no database, `fitters.py` the one file that touches statsforecast), its own image `fpa-baseline-job` (`Dockerfile`, 7 files), Container Apps Job `job-baseline` as `id-jobs` (no new identity, no new database right). Migration V017 adds seven columns to `plan.ModelRun` (DATA_CONTRACT.md, section 3.3).
- **The series** are read from the database, not listed in code: the revenue accounts and the non-payroll accounts of `demo.Account`. Until 4.10e1 each was fitted by region of `demo.Region` (44 series, key `<account code>:<region>`); since 4.10e1 see "4.10e1 as built".
- **History.** The job uses **all** actual months up to the as-of month, at most 36 (26 at the time of writing). The page shows the last 24. The backtest hides the last 6 months, so it trains on 20 of 26. A series needs at least 18 months (6 test + 12 training), otherwise it is skipped and named in the run message.
- **Methods** (the page's order): AutoETS (page name "Exponential smoothing"), Ensemble, Theta, AutoARIMA ("ARIMA"), SeasonalNaive ("Same as last year"). All fitted with a 12-month season. Forecasts and band edges are clamped at zero (revenue and costs cannot be negative).
- **Two approximations, stated plainly (owner decision 2026-12-07; the same words go into the (?) tooltips of the Baseline page in 4.2b):**
  1. **MASE here is not the textbook MASE.** It is the method's absolute error over the 6 test months divided by the absolute error of the **Naive benchmark** (the last training month repeated) over the same 6 months. 0.38x means a 62% smaller error than repeating the last actual month. It is a ratio of two test-period errors; the textbook MASE scales by the in-sample one-step naive error instead.
  2. **The ensemble's 80% band is the mean of the three bands** (AutoETS, AutoARIMA, Theta); the ensemble forecast is the mean of the three forecasts. That is an approximation, **not a statistical interval of the ensemble**.
  WAPE is the total absolute miss over the 6 test months as a percent of the total actual; bias is the forecast total minus the actual total as a percent of the actual total (positive: tends to forecast too high).
- **Fallbacks.** When a method cannot be fitted (the library raises, or the answer has missing values or a band that does not contain the forecast) the next one of its chain stands in: ARIMA and Theta to AutoETS, AutoETS to seasonal naive. The row keeps its own method name, `FallbackUsed` = 1, and says which method stood in and why. The backtest and the forecast of a row always come from the same method: if only the final fit needs the fallback, the backtest is redone with it. `SeasonalUsed` says whether the fitted model really kept a yearly seasonal part (read from the model, not assumed).
- **Most accurate** = the lowest WAPE of the 6 test months; ties go to the page's order. The seasonal naive row can win (it is a candidate, as in 5.2).
- **What the first Azure runs showed (2026-12-07).** No fallbacks. Total revenue misses by 1.7% over the test months; marketing programmes and travel by region are lumpy and miss by about two thirds, which the page (4.2b) should show as a wide range rather than hide. Few series fit a seasonal model (exponential smoothing 5, ARIMA 15, Theta 1 of 44) because 26 months are barely two seasons. Figures: DEPLOYMENT.md section 17.
- **Skip when unchanged.** The run stores a SHA-256 of the history, the rules and the library version. If the latest run has the same hash nothing is computed or written (the `app.JobRun` row says so); `--force` overrides. The newest 5 runs are kept.
- **How the app uses a run.** The API reads the newest run with the context (cached 10 minutes). A run is used only if its as-of month and its 12 forecast months are the database's now; otherwise the baseline is "not available yet" (the monthly roll moves the window at 03:00 UTC, the job runs at 04:00 UTC). Statistical revenue = the sum of the revenue series (6 since 4.10e1; 12 before), each with its most accurate method (since 4.2b: the draft's own method where one is chosen). Its 80% band = the **sum** of the series' bands, deliberately wide because regional errors tend to move together; the anomaly rule (section 4.8) and the dots on the P&L revenue row use it. The P&L History tab shows, for every revenue and non-payroll account and for total revenue, the statistical forecast and range (sum over regions).
- **Rules live.** Anomaly, statistics gap and baseline fallback (Home) read the latest run; no number of Home, P&L or the engine depends on it (tested: `/calculate` and `/pl` are identical before and after a run, apart from the attention items, the anomaly months and the new `statistical` part of the cell detail).
### Milestone 4.2b as built: the Baseline page (owner-visible notes)
- **Page.** Series picker (grouped by account, 14 entries since 4.10e1), run time and run log, chart (24 months of history, shaded test, five method lines, the selected method's band, chips), the sentence written by code, the method list, and the gap card. All numbers come from `GET /baseline`; the browser calculates none.
- **Method choice** is per series and stored in the draft. Choosing the most accurate method again forgets the choice, so the series follows future runs. Home (anomaly and gap items), P&L (dots and History tab), Excel and the gap card all use the draft's choice.
- **Sentence.** "80% chance it lands between" for a single method; the ensemble says "Its approximate 80% range for that month is". A range too narrow for the short form is written in thousands (so it never reads "EUR 1.1M and EUR 1.1M"). A series whose best method missed by more than 25% in the test adds: "read the range, not single months".
- **Method list.** "Same as last year" is tagged "Candidate". A ratio above 1 reads "larger error".
- *(Superseded by 4.10e2: the card follows the series and the Align button is gone.)* **Gap card** (owner additions, 2026-12-08): besides the gap tag it always says whether driver revenue is inside the statistical 80% range for the 12 months ("aligning is optional" when inside and a gap is left; "review the drivers" when outside) and how the statistics ran in the test ("ran 1.7% low"). The Needs-attention rule stays at 3%. That range is the sum of the monthly bands of the revenue series, so it is wide (section 10, 4.2a notes).
- *(Superseded by 4.10e2: the card follows the series and the Align button is gone.)* **Align drivers to statistics.** A preview first ("What you would have to believe": new business, new ARR, ARR at the last month, revenue, EBITDA, gap), then Apply or Cancel. One factor scales new business of every region. **A factor outside 50% to 150% is marked "implausible assumption" in amber with one sentence why, and the button reads "Apply anyway"** (owner decision). It applies to the selected scenario; aligning Base also moves Upside and Downside if they were not edited, and the preview says so. If no factor of zero or more can close the gap, the preview explains why and nothing can be applied. **Undo** restores the drivers from before the first alignment and survives a reload. The driver note gets "Aligned to statistics: new business x 0.21."; that sentence does not count as the visitor's comment for the unusual-driver rule.
- *(Superseded by 4.10e2: the card follows the series and the Align button is gone.)* **On the data of 2026-12-08 (as-of Nov-26)** drivers are 4.3% above the statistics and still inside the range; closing the gap needs new business at 21% (Base), because new business is only about 5% of next-12-month revenue. The card and the preview show both facts, so aligning is a choice, not a correction.
- **Storage, no schema change.** Chosen methods and the undo record are one reserved row of `plan.DriverSet` with ScenarioId `_baseline` (like `_ui`). Publishing (4.7) must skip both.

### Milestone 4.2b follow-ups as built (owner-visible notes; from the owner's click test, 2026-12-08 to 10)
- **One number style in the summary sentences:** below €1M in thousands (€973K), €1M to €10M with two decimals (€1.11M), €10M and above with one (€33.3M). A range whose two ends would still print the same figure is written in thousands (€1,118K and €1,122K). Home, P&L and the gap card keep their own formats.
- **Lumpy series** (the most accurate method missed by more than 25% in the test) get a different sentence: "Marketing programs in LATAM averaged €11K a month over the last 12 months (€127K in total). The most accurate method (Same as last year) expects €127K in total over the next 12 months (€11K a month); single months range from €0 to €96K (80% range). Your draft uses Theta: €104K in total. In the 6-month test the most accurate method missed reality by 89.9% on average, …". It always names the most accurate method; the "Your draft uses …" clause appears only when the draft's method for the series is another one. The range is the lowest low and the highest high of the 12 forecast months (for the Ensemble it says "approximate 80% range").
- *(Superseded by 4.10e2: the card follows the series and the Align button is gone.)* **Align preview, covenant line.** The preview recalculates every scenario with the aligned drivers (Upside and Downside follow Base) and shows the tightest test of the minimum-EBITDA covenant, before and after: "Covenant (Downside, Sep 27 test): EBITDA last 12 months €3.07M → €2.61M, limit €3.35M. The breach gets worse." It is **red** when aligning breaks the covenant or makes an existing breach worse, plain otherwise (still within the limit, the breach remains, or aligning would end it). The numbers come from the engine.
- **Chart readability.** A page-drawn legend (like Home's) names **Actual** (black line), each method (a click hides or shows its line) and **80% range (<selected method>)**; "Same as last year" reads "Same as last year (last year's values)" there and in the tooltip. A dashed vertical line marks **Today: Nov 26** (the last actual month). The shaded test period is explained under the legend in plain words: "Test: each method forecast Jun–Nov 26 from data up to May 26; compared with the actuals". **Default view (owner decision 2026-12-10, replacing a first version that drew only the selected method):** Actual, all five method lines and the band of the selected method. Picking a method in the list keeps every line as it is and only moves the band and the bold line to it; the selected method's line is always drawn.

### Milestone 4.3a as built: the Drivers page, Revenue and People (owner-visible notes)
- **Split.** 4.3a is the shared frame (header, tabs, KPI strip, reset, scenario handling) and the Revenue and People tabs. Costs, Capex and FX show "This tab arrives in the next update" until 4.3b; the forecast uses their default drivers.
- **No engine, database or infrastructure change.** `/calculate` additionally returns `drivers` (what the selected scenario was calculated with), `reference` (the same scenario with default drivers and the same adjustments, for "vs default drivers") and `presetText`; `/context` returns the departments (name, headcount now, payroll account) and the open deals. With default drivers every number of Home, P&L, Excel and Needs attention is unchanged (compared before and after).
- **Editing Upside or Downside** (owner decision) gives the scenario its own copy of the drivers; it then stops following Base. **Follow Base again** removes the copy. The page says which of the two states a scenario is in. The preset multipliers themselves raise no note; an edit of an Upside or Downside copy is compared with the unchanged preset.
- **Reset all to last 12 months** is on the Base scenario and asks twice (one click would throw away every typed value). It also forgets the alignment that could be undone.
- *(Superseded by 4.10e2: the card follows the series and the Align button is gone.)* **Undo after Align** (owner decision) restores only the new business of each region and removes the alignment sentence from the comment; other drivers changed after aligning stay.
- **Recalculation** starts 150 ms after the last change; autosave stays at 1 second. An invalid entry turns the box red and the last valid result stays. A comma is read as the decimal mark only with one or two digits after it ("1,000" is rejected rather than read as 1).
- **Unusual-rate notes** open the Drivers page on the right region and scenario. The same sentence shows under the rates.
- **Output tables** show what the adjustments add on a line of their own ("Adjustments"), so every column adds up. The last column is the sum of the months; balances show the value at the end, an opening balance the first value, cost per head the monthly average.

### Drafts and the monthly roll (fix after 4.3a)
Drivers and adjustments hold months as positions (0 = the month after the as-of month). A draft therefore carries the as-of month its positions count from (`plan.ForecastVersion.AsOfDate`; in the API `asOf` of `/drafts/current`). When the actuals have moved on, the draft is moved to today's window as it is read, and a page left open over the roll is moved as it saves (`app/rolls.py`; no database change):
- monthly values (new ARR, pipeline created, hires) stay with their calendar month; the months that became actuals are dropped and the months that enter take the default drivers;
- seasonality repeats yearly, so each calendar month keeps its value;
- named deals and one-off items move with their month; one whose month is now actual is removed;
- adjustments keep the months that are still forecast (a total spread over several months shrinks with them); a shift whose target month has passed is removed;
- the EUR/USD of the first and of the last forecast month stay as typed: they are positions in the window by definition.

Since 4.3b a notice says so (below). A draft that was already saved again after an earlier roll cannot be repaired.

### Milestone 4.3b as built: the Drivers page, Costs, Capex and FX (owner-visible notes)
- **No engine or infrastructure change. One database addition:** the setting `Fx.BudgetRateUsd` (migration V018, DATA_CONTRACT.md), because the data had no exchange rate for the Budget. It is shown for comparison and no calculation uses it; without the row the page leaves the line out. With default drivers every number is unchanged (compared before and after).
- **API.** `/context` returns, for every non-payroll account and every method, the value and seasonality of the last 12 months, the last actual EUR/USD rate and the Budget rate. `/calculate` returns the selected scenario's P&L at constant currency (the rate held at the last actual one in every month).
- **Costs tab.** All 15 cost accounts by function; the 7 payroll accounts are read-only and tagged "from People". Changing the method of an account fills in the last-12-month value and seasonality of the new method. Seasonality is edited one account at a time ("Reset to last year", "Flat"). One-offs need an amount above zero and a description; a saving is an adjustment (4.4).
- **Capex tab.** Share of revenue, equipment per new hire and projects; the output shows capex by category, EBITDA, free cash flow and the cash balance.
- **FX tab.** The rate path, the last actual rate (the reference) and the Budget rate, North America subscription in dollars and euro, and a bridge from EBITDA at constant currency to EBITDA: effect on revenue, on hosting cost and on the other costs that follow revenue.
- **What a change reaches.** Costs move EBITDA, cash, the covenant tests and the EBITDA and covenant lines of the Align preview; capex moves cash, free cash flow and the liquidity test, not EBITDA. Neither moves the Baseline gap, which compares revenue; FX moves revenue and therefore the gap too. The Excel export holds the P&L, so it shows cost and FX changes but not capex or cash.
- **Roll notice.** "Your draft moved to the new month: Dec 26 is now an actual." (or "… the new months: Dec 26 to Feb 27 are now actuals."), only when the draft holds drivers or adjustments. It stays until **Dismiss**, also over a reload (`ui.moved` in the draft).
- **Reset** now waits 8 seconds for the second click.

### Milestone 4.4 as built: the Adjust page (owner-visible notes)
- **No infrastructure or database change.** The table `plan.Adjustment` and the engine's four types existed since 4.1. With no adjustments every number is unchanged (compared before and after).
- **API.** New `POST /adjustments/preview`: the account before and after, the EBITDA effect, why it cannot be saved (replace conflict, or a line below zero in any scenario) and warnings. `/calculate` also returns `negatives`: lines that adjustments leave below zero. Saving a draft with two replaces on one month is refused.
- **Page.** List with on/off, edit, delete (an **Undo** for 8 seconds), the EBITDA effect of each and of all, overlap rows highlighted; the 5-step form with a (?) on every step and a live preview of 12 months. At most 50 adjustments.
- **Negative result.** The form refuses to save it. If a later driver change leaves a saved adjustment taking more than there is, nothing is clipped or switched off; the row says so in red. Blocking the publish for it belongs to 4.7.
- **Where** is a label: the engine changes the account, and the publish allocation (4.7) spreads the amount by the usual mix.
- **ARR** does not move with a revenue adjustment; it comes from the drivers.
- **P&L and Excel.** The cell detail lists each adjustment in words with its reason (the Revenue total lists those of all revenue accounts); the export's Notes sheet uses the same words.

### Milestone 4.5 as built: the Scenarios page (owner-visible notes)
- **No infrastructure or database change.** With default drivers and no adjustments every number of Home, P&L and cash is unchanged (compared before and after).
- **API.** New `POST /scenarios` (`app/scenarios.py`). It takes the scenario numbers from the same engine run as Home and P&L, and Budget and Last published from `demo` and `rpt`.
- **Cards.** Revenue, EBITDA and lowest cash, with the difference to Base; what the scenario changes; "Follows Base" or its own drivers, with **Follow Base again**; **Show on all pages** selects it.
- **Chart.** Actuals, the three scenarios, Last published and Budget, all drawn by default; legend, "Today" line, quarter-end labels, the +1/+3/+6/+12 month chips of Home for the selected scenario. Home and Scenarios share one chart (`charts/TimeChart.tsx`), so Home gained the "Today" line.
- **Compare.** Default **Next 12 months**, without the Budget column when the Budget is a fiscal year that stops earlier (4.11c: a line above the table says why, so a 12-month table is never next to a 10-month Budget). **Fiscal year FY27** compares every column, the Budget included, over the whole fiscal year: the actual months so far (the same actuals in every column; the Budget keeps its own plan for them) plus the forecast months (4.11d: "Fiscal year FY27 · 2 actual + 10 forecast months · Oct 26 – Nov 26 and Dec 26 – Sep 27 · same months for all"). When the Budget covers all 12 months there is one table with every column. Balances (ARR, headcount, cash) are the value of the last month, and a cell that stops earlier names its month. € thousands.
- **Free cash flow** has three rows: before interest (as on Home), interest income, with interest (as in Power BI). The Home tile and the Capex tab now say "before interest".
- **Covenants.** The tests and limits of Home. Budget and Last published are tested on the actuals up to the as-of month followed by their own months; a quarter they do not cover is left out. The cell names the first breach and the tightest test (least room as a share of its limit).
- **Bridge.** From and To are any two of Base, Upside, Downside, Budget and Last published (default Base to Downside; the choice is not saved). With the Budget it covers only the months both have and says so. Non-payroll is one step per function.
- **Rounding rule.** From and To are rounded to the euro; the eight steps are rounded (largest remainder) so that they add up to exactly To minus From, and none moves by as much as €1.
- **Sentence.** Written by code in € thousands: the change and the two biggest steps. The totals are in the table. The AI sentence and the AI scenario box come in 4.8.

### Milestone 4.6 as built: the Cash page (owner-visible notes)
- **No infrastructure or database change.** With default drivers and no adjustments every number of Home, P&L, Scenarios and cash is unchanged (compared before and after).
- **API.** New `POST /cash` (`app/cash.py`). The flows are the engine's, the covenant tests are the ones behind Home's red note and the Compare table. The worst case moved into the engine (`worst_case`), so `/calculate` and the page use one version.
- **Headroom over minimum liquidity** is the covenant test's own definition: month-end cash only (the undrawn €5M facility is not counted) minus the €5M limit. The KPI is the lowest of the 12 months; the covenant table shows the same figure for that month. Oct and Nov of the next year fall after the last test date; the KPI says so when its month is one of them.
- **Assumption tags** are written by the server from the settings the engine uses. Customer days: "~47 days (actuals 53)"; the (?) says the forecast collects faster than the actuals, so cash is on the optimistic side (words follow the numbers). Suppliers show "(actuals N)" only when the two differ (today both are 35).
- **Monthly table.** Payments negative; free cash flow before interest, interest, then net cash flow with interest (Power BI's free cash flow). € thousands, each cell rounded on its own.
- **Waterfall rounding rule.** Opening and closing cash are rounded to the euro; the eleven steps are rounded (largest remainder) so that they add up exactly, and none moves by as much as €1.
- **Budget and Last published** have only cash totals in the database, so they are on the chart (and Last published in two KPI comparisons), not in the table or waterfall.
- **Covenants.** One column per test date; the page's switch (Base / Upside / Downside / Worst case) starts from the page's scenario and is not saved. For the quarter now running only its forecast months count for liquidity.
- **Excel.** The P&L workbook has a new sheet "Capex and cash" (capex by category, the monthly cash flow, the covenant tests); the Cash page has a **Download Excel** button for it. The CSV is unchanged.

### Milestone 4.7, the official version, as built (owner-visible notes)
- **Who makes it.** Only `job-official`. The roll-forward no longer publishes a version, so the old sample engine makes no new ones. It is the same engine as the app (default drivers, no adjustments, scenario Base), published through `plan.usp_PublishVersion`. Versions made before this stay as they are.
- **When.** Every day at 05:00 UTC, and it publishes only if the last calendar month is closed, that month has no published official version, and the statistical baseline for it exists. Normally that is the 1st of the month. For about two hours between the roll-forward and the job, the app shows the previous official version as "last published".
- **Overdue.** If it still cannot publish from the 3rd of the month on, the run fails and the owner gets the failed-job e-mail.
- **Rehearsal.** Until the new engine has published its first official version, a day with nothing to do runs the whole publish on a throw-away version and rolls it back, so a problem in Azure shows in December, not on 1 January. Nothing is kept; the result is in `app.JobRun`.
- **What is stored** (also the base of the visitor publish, section 4.9): subscription and usage revenue by region and product as the forecast splits subscription revenue, other accounts by the usual mix; the price uplift is part of expansion ARR; headcount rounded so the departments add up; free cash flow includes interest income (the definition Power BI uses; the app's "before interest" is free cash flow minus interest income).
- **Approximations in the forecast value added steps.** The statistical baseline has no payroll series, so the Statistical step repeats the last actual payroll month; its ARR is the statistical subscription revenue of the month x 12.

### 4.7 publishing, as built (FS-41, FS-42, FS-43, FS-45)
- **Checks** (`app/checks.py`). *Fails* (stop the publish): the ARR bridge or the cash flow does not add up or a line is below zero in the published scenario; an adjustment takes a line below zero in **any** scenario; a retention rate moved more than 25% with no comment (a note on the region, or a comment on the check). *Warnings* (need a comment): every amber note of "Needs attention" for the chosen scenario, and covenant breaches in any scenario. A comment is the same acknowledgement Home stores. A covenant breach stays a red note on Home after it was commented.
- **With the default drivers Downside breaches a covenant**, so even publishing Base needs one comment.
- **Workflow.** The server runs the checks again at Submit and at Publish. A change of the forecast after Submit or Approve returns it to Draft; opening pages, choosing a scenario and rewording a comment do not. A monthly roll also returns it to Draft. After publishing the version is read-only until "New version from…".
- **All or nothing** (`app/publish_api.py`). Everything published is computed from the stored draft. The browser sends the four totals it shows; a difference above €1 refuses the publish, and the procedure compares them again with what it stored. One transaction: name, counters and rows, or nothing. Asking again after a lost answer returns "published" and writes nothing.
- **Free cash flow** is shown in both definitions, before interest (this app) and with interest (database and Power BI).
- **Limits:** 3 per session per UTC day (the procedure), 6 per network address and 30 in total (`app.RateLimit`; the address only as a salted hash). **Text filter** (`app/textfilter.py`) on name, comment and nickname: a limited character set, no links, no `@`, no 7 or more digits in a row (years are allowed), a short list of rude words, and not "official" or "system" in a name or nickname.
- **While publishing** the dialog says it can take up to a minute (about 30 seconds on the live site).

### 4.7 history and accuracy, as built (FS-46, FS-47)
- **No database or infrastructure change.** New routes `GET /versions`, `GET /versions/{id}?scenario=` and `GET /accuracy` (`app/versions_api.py`, `app/accuracy.py`). All three only read.
- **History** lists the official versions (the newest 24) and the visitor's own published ones, with revenue, EBITDA, ARR and cash read from the `rpt` views. Another visitor's version is neither listed nor comparable (404).
- **Compare** puts the stored forecast (the scenario shown on all pages) next to a version, over the months both forecast, with a difference column. Older versions share fewer months, and the heading says which.
- **Forecast value added** takes the latest official version with at least three actual months and shows the same WAPE Power BI computes, for revenue, EBITDA or ARR. The changes are between the printed errors, so the waterfall adds up on screen. Until April 2027 the scored version comes from the old sample engine, and the page says so: the first official forecast of this app's engine is FC Jan-27, which has three actual months once March 2027 is closed.

### 4.8 AI scenario, as built (FS-48, FS-52)
- **Place:** under the scenario cards on Scenarios. Next to the mockup it adds the "sent to Claude" note, the "Left out"
  list, the effect table and a "Remove" button on each AI scenario's card.
- **Nothing is saved** until "Apply as new scenario". A proposal whose drivers or adjustments have changed since it was
  made cannot be applied.
- **"Q1" is the fiscal quarter** (October to December). Without a year it means the nearest such quarter only, and the
  result shows the months used.
- **Top bar:** "N AI runs left this hour", or "No AI runs left today", "AI is resting for today", "AI is off". Without AI
  every page works as before.

### 4.8 commentary and bridge summary, as built (FS-49)
- **Board commentary** sits under the P&L table. The program's points are shown first and cost nothing; "Write with AI"
  replaces them with Claude's, and a tag says which of the two is on screen. "Copy" copies what is shown.
- **Bridge summary:** "Summarise with AI" under the EBITDA bridge replaces the program's sentence.
- **The AI's text belongs to the figures it was written for.** A change of the drivers, adjustments, scenario or
  comparison brings the program's text back.
- **A rejected answer is asked for once more**; both calls are one run for the visitor. If the second fails too, the
  program's text stays with a sentence saying so.
- **Limit of the check:** it verifies figures, directions, periods and style, not the reasoning of a sentence. The (?)
  says so. In the mockup the tag reads "all figures verified"; here it reads "Written by AI, figures checked".

### 4.8 end-to-end test, as built (FS-53)
- **Where:** `apps/forecast-studio/e2e/` (how to run it: its README). Python and Playwright, so it uses the database
  tools directly.
- **On every pull request** (CI job `forecast-e2e`): a SQL Server in a container, the database built from the migrations
  and seed files and rolled to a fixed month (as-of Nov 26), the real API and website build, Cloudflare's test keys and a
  stand-in for Claude. The browser also asks for one AI commentary, so the AI path is covered at no cost.
- **On the live site:** Turnstile blocks automated windows (tried by the owner on 2026-12-11: the check never passed and
  nothing was published). The live half of FS-53 is covered by the owner's manual click tests. `prod_run.py` stays: it
  says why it stopped, uses a new empty profile and no AI, and if it ever gets in it hides its own version
  (`plan.usp_ArchiveVersion`). It refuses to run near a Power BI refresh or when it cannot reach the database. The pull
  request test runs this command too, against the local app.
- **Not covered by the browser test:** Power BI itself (checked by the owner's click tests) and the live Claude API.

### 4.9a saved drafts, as built
- **What a visitor sees.** "Start again with…" (top-bar pill; "New version from…" until 4.9b) asks "Save your current draft first?" when the draft has changes that
  exist nowhere else: a name box (the draft you opened from, else "Draft 12 Dec"), **Save and continue**, **Replace without saving**,
  **Cancel**. A used name asks before it is overwritten; a full list (5) says to delete one. **Publish → History → Your saved
  drafts** lists them (name, saved date, **Open**, **Delete** after a question). Names go through the same text filter as publishing.
- **What is stored.** A saved draft is one more `plan.ForecastVersion` row of the session (`Status` Draft, `SavedName`,
  `SavedAtUtc`) with its own copy of the driver sets, adjustments and acknowledgements (migration V021). The working draft never
  has a name, so "the session's current version" is the newest row **without** a name and publishing, the history and Power BI never
  see saved drafts. **Open copies**: the saved draft stays as it is; the working draft remembers where it came from
  (`ui.fromSaved`) so the box offers that name again. The limit is the setting `Draft.MaxSavedPerSession` (5).
- **"Unsaved" means:** the working draft is not published and differs from the default drivers, from the official starting point
  and from every saved draft (`forecast_of`, the same comparison the workflow uses). So nothing is asked when there is nothing to
  lose.
- **Clean-up.** Saved drafts go with the rest of an idle session (`usp_DeleteStaleDrafts`, 30 days after the last visit).
  Deleting one goes through `plan.usp_DeleteSavedDraft` (the API role has no DELETE on versions or driver sets).
- **Deploy order.** The database and API deploys run in parallel on merge. The API looks for the column `SavedName` before it uses
  it (`drafts.saved_available`; a "not yet" is looked at again every 30 seconds), so an API that starts first behaves exactly as
  before: the history card is hidden, the question is never asked, and saving answers 503 "not available yet". Tested on a
  database built without V021 (`tests/test_saved_drafts.py`).
- **Not in 4.9a:** the popover groups and the read-only view (done in 4.9b) and the Power BI version slicers (4.9c).

### 4.9b version menu and read-only view, as built
- **The menu (top-bar pill).** Scenario; **Work on** (your draft with **Save as…**, your saved drafts: click to open a copy, after the save-first question); **Compare with** (last official forecast, your own published version, Budget locked with a tooltip and no button); **Start again with…** (default drivers, last official forecast, your published version). "New version from…" is now "Start again with…" everywhere: it replaces the draft, it does not add a second one.
- **Save as…** is the save-first box without anything being started. It is off while a published version is open (it is already kept in History) and while a version is being looked at.
- **Read-only view.** Choosing a version under Compare with fetches its stored inputs (`GET /view/{official|mine}`) and every page calculates them with today's engine, exactly as for a draft. Your own draft is saved first and stays on the server untouched; nothing the pages do is saved while looking (choosing a scenario is local). A bar says "Viewing FC … · read-only" with **Back to your draft**. Editing is refused with a plain message; publishing is replaced by a note on the Publish page; applying an AI scenario is switched off; History's Compare is off (it compares your draft). **Excel and CSV exports stay** and hold the viewed version, named after it (`forecast-studio-pl-FC-Dec-26.xlsx`, `?version=official|mine`).
- **Comparisons.** Looking at the last official forecast stops comparing it with itself (the "last published" line and tiles say so; the P&L compares with the Budget). Looking at your own published version keeps the comparison with the last official forecast, because that is a different version.
- **The check (owner's change a).** The server recalculates the viewed version's revenue, EBITDA, ARR and cash and compares them with the figures stored when it was published (`rpt`, the views Power BI reads), within €1. Agreement is stated in the bar; a difference names each figure and its size; a version made for earlier actual months says that the pages show its inputs on today's months.
- **Limit found while building it.** Every official forecast made so far (FC Jul-26 to FC Dec-26) was made by the earlier sample engine, which stored no inputs the app can use. Looking at one answers "was made by an earlier version of the engine, so its inputs cannot be shown. See it in Publish → History." The first official forecast made by `job-official` (FC Jan-27, 1 January 2027) and every published version of a visitor can be shown.
- **No database change** in 4.9b.

### 4.10e2 The Baseline card follows the series, as built
- **One series, one driver.** Every baseline series has a counterpart in Drivers (4.10e1): subscription revenue of a region (that region's **churn**), usage revenue (**usage as a % of subscription**), services revenue (**billing per consultant**) and each non-payroll cost account (**its rate**, whichever method it uses). Payroll has no series. `app/compare.py` reads the drivers' side from the engine's own output (the regional subscription cells, or the account's row of the P&L, before adjustments) and `POST /baseline/compare` answers for the selected scenario.
- **The conclusion, said plainly** (code writes it, from the numbers): *agree* when the two differ by 3% or less (the Needs-attention limit) **and** the drivers are inside the statistical range; *plausible* when they differ more but the drivers are inside the range ("Your drivers are plausible: 8.0% above statistics, inside the statistical range."), or when they differ by 3% or less but sit just outside the range ("Your drivers are plausible: 1.9% above statistics, just above the statistical range but within the 3% line.", 4.11b); *high* or *low* when the drivers are outside the range. The range is the sum of the monthly 80% ranges: deliberately wide.
- **What would have to change.** When the views do not agree, the page names the one driver and the value at which they would: "For your drivers to match statistics, EMEA churn would have to go from 5.1% a year to 9.8% a year." Usage, services and costs are straight lines of their driver, so the value is exact from two engine runs; churn compounds, so it is found by halving (at most 60 runs, to the euro). If no value the field accepts closes the gap, it says so and by how much the nearest end still misses ("No value of this driver closes the gap: even with EMEA churn at 0.0% a year, your drivers would give €x, still below statistics. Another driver would have to change."). **Open this driver** goes to Drivers (tab, region, field or account), marks the field and shows a bar "You came from the Baseline: …".
- **Adjustments** made on the P&L are not part of the comparison (it holds statistics against the drivers); when one touches the account the card says by how much.
- **Needs attention.** "Driver-based revenue is +4.3% vs the statistical forecast" still compares total revenue; its click now opens the Baseline on the revenue series where the drivers and the statistics are furthest apart, in euros.
- **Removed.** The "Align drivers to statistics" button, its preview and Undo, `POST /baseline/align`, `app/align.py`, and the total-revenue `statistics` block of `/calculate` (the card no longer reads it, which also makes `/calculate` cheaper). An older draft that still carries an alignment record loads as before; nothing writes one any more.
- **Why the total gap shows more flagged months since 4.10e1** (found in the owner's live check of 4.10e1): see PROGRESS.md. In short, the total range got narrower because services revenue and the cost accounts are now fitted company-wide and the old range was the sum of four wide regional ranges; the subscription range did not change. No change to the rule was made.
- **No database change.**

### 4.10e1 The baseline follows the drivers, as built
- **Level.** The statistics are now fitted where the drivers are set: **subscription revenue (4010) by region (4 series)**, **usage (4020) and professional-services (4030) revenue company-wide**, and **the 8 non-payroll cost accounts company-wide**: 14 series instead of 44. Payroll has no statistics ("follows the hiring plan"). The series key is `<account code>:<region>` for 4010 and `<account code>:All regions` for the other ten accounts. The rule lives in two places that cannot share code (the job has its own environment): `baselinelib.series_key` and `app.baseline.series_key`; a test makes them agree.
- **Why.** Revenue drivers (price, churn, new customers) are set per region only for subscription; the others are company-wide, so a statistical series by region for them could not be compared with anything the visitor changes.
- **Job.** `CONFIG_VERSION` 3, so the first night after deploy writes a new run even when the actuals did not change. A company-wide series is the sum of the regions of the same account and month. The run takes about a third of the time (11 s instead of 33 s on this PC).
- **What did not change.** Published versions keep the statistical figures stored when they were published (`plan.PublishedStepValue`, read by `rpt.ForecastAccuracy`); `plan.ModelRun` is not read by Power BI. Proven on a throw-away database with the before/after hashes of both (identical). A draft's method choice for a company-wide account made under the old key (for example `4020:EMEA`) no longer applies and that series goes back to its most accurate method.
- **No database change** (the content of `SeriesKey` changed, not the structure; `DATA_CONTRACT.md` says so).

### 4.10i The publish name and the Forecast Versions page, as built
- **Publish window name.** It starts as the name of the scenario that is published, worded as the page words scenarios (`suggestedName` in `publish/model.ts`: "Upside scenario", "AI scenario 1", cut to what the server accepts; the server's own suggestion only when there is no scenario). It follows the scenario switch inside the window until the visitor types a name of their own; after that it stays. It is still editable and goes through the same text filter and the same `· v<number>` suffix (nothing new is stored; `ForecastCase` is unchanged). Power BI already shows the version name, so the scenario name is visible there.
- **Forecast Versions (Power BI).** One line under the slicers: "Nothing selected = the latest official version (★) only. Visitor versions show only when you pick one in the Version list." Visitor versions stay public (owner decision); the line only says how to find them. The "Published versions" table shows the version comment in full (wider column, wrapped), so the sentence on the first official version of a new engine ("Method change: the January price increase now applies to January renewals only.", see 4.10j) can be read there. Made in `powerbi/scripts/build_report.py` (`page_versions`); no model, measure or data change.

### 4.10h Publish clarity, as built
- Exactly one scenario goes to Power BI: the one selected ("Scenario shown on every page"). The Publish page says so with `publishLine` (`publish/model.ts`): "You publish: AI scenario 1 (Custom). Base, Upside and Downside are not published." It is shown above the figures, in the publish window under the scenario switch, and after publishing as `publishedLine` ("You published: …. Only this scenario is in Power BI; the other scenarios were not published."). A name that already contains "scenario" is not given a second one. No server change: the published scenario was always the one in the request.

### 4.10j The January price increase, as built (engine 1.1.0)
- **Why.** On a clean Base, driver-based subscription revenue sat about 4% above the statistical trend and Home flagged 8 months outside the statistical range. The cause: the engine added the price increase (3%) to **all** opening ARR in January, while contracts renew all through the year, so only about one twelfth of the ARR renews in January. History agrees: January expansion is about 0.3% of opening ARR above a normal month in every region, which is 3% on one twelfth.
- **The rule.** `upl = open × uplift/100 × JANUARY_RENEWAL_SHARE` in January, with `JANUARY_RENEWAL_SHARE = 1/12`, a named constant in `engine/core.py`. The driver and its label stay "Price increase at January renewals, %" (company setting 3.0). The mockup applies the increase to all ARR; this is the one deliberate difference from it, so the golden test compares with the mockup with the share set to 1 and a separate test pins the 1/12.
- **Engine version 1.1.0** (`ENGINE_VERSION`). Every number that comes out of the engine moves for the same drivers: Base subscription revenue for the next 12 months is about 2.4% lower (clean Base: total revenue 36.63M to 35.87M, EBITDA 4.48M to 3.87M). Saved drafts recompute; published versions keep their stored figures.
- **Official versions say so.** The first official version made by an engine that has a note in `official_job.METHOD_CHANGES` (the first one by 1.1.0 is FC Jan-27) carries the sentence "Method change: the January price increase now applies to January renewals only." after the usual comment. Power BI shows it as the version comment, so a viewer who sees the forecast drop against FC Dec-26 can read one reason for it. Later official versions carry the usual comment.

### 5.0 One forecast source for Base, Upside and Downside
- **Before.** Power BI's Forecasting & Scenarios page read Base, Upside and Downside from the seed-and-roll data in `demo`, the app calculated them with its engine: two forecasts (for the next 12 months from Dec 26, Power BI Base EUR 36.56M revenue and 4.17M EBITDA against the app's 36.01M and 3.67M).
- **Now.** `app/case_sync.py`, called by `job-official` after the publish, writes the engine's three cases to `demo` (all four tables Power BI reads, full grain; segments by the last 12 months' actual mix). Only a case that differs is written. See DATA_PLATFORM.md "One forecast source" and DATA_CONTRACT.md v1 (5.0). The Upside and Downside are the engine's presets; the Downside is harsher than the old seed one and may breach covenants.
- **Failure.** A sync error fails the job loudly (alert) but the official version is already committed.

### 5.1 Dark mode
- **What.** The app has a light and a dark mode, one set of colour tokens (`web/src/styles.css`, top). First visit: **dark, whatever the device prefers** (changed in 5.4; 5.1 followed the device). A button in the top bar, next to the AI runs counter, cycles **dark (moon) → light (sun) → auto (screen, "Auto: follows your device") → dark**; the icon always shows the current mode and the button has an accessible label; every choice is kept in `localStorage` (`fs.theme` = `dark`, `light` or `system`; no key means dark). The landing page and Power BI are unchanged.
- **How.** `public/theme-init.js` is a plain script in `<head>` that puts the saved mode on `<html data-mode>` before the first paint (no white flash; a separate file because the Content-Security-Policy allows no inline script). The stylesheet has the light tokens on `:root`, the dark tokens twice (inside `@media (prefers-color-scheme: dark)` for `system`, and on `[data-mode=dark]`), as in the design mockup; a test checks the two dark blocks are identical. Charts draw on a canvas, so they read the tokens with `paint()` (`src/theme.ts`) and redraw when the mode or the device changes. Chart lines, method colours and the bars of the bridge are tokens too (`--ln-*`, `--m-*`, `--br-*`); the legends use the same tokens.
- **Dark values (mockup):** page `#191919`, cards `#1f1f1f`, text `rgb(255 255 255 / .93)`, muted text `/ .57`, borders `/ .04`, tints `#1a2531` (info), `#402020` (negative), `#18291a` (positive), `#2b2519` (warning), and lighter text colours for success, danger, warning and info.
- **Contrast.** `src/theme.test.ts` computes WCAG contrast for 44 text pairs in each mode (text, muted text, positive, negative, warning and info colours on the page, the card and their own tints, button text, tooltip text): all reach **4.5:1**. Chart lines and bars reach 3:1 on the card (the thin grey Budget line 2.4:1, drawn solid and 1.5 px; it is told apart by its colour, its weight and its legend), and the six main lines (Actual, Base, Upside, Downside, Last official, Budget) stay apart in both modes. Four light colours were darkened a little to reach 4.5:1 (muted text, positive, negative and the bridge total bar).

### 5.2 Mobile layout
- **What.** Below **768 px** (a phone held upright) the app has its own layout: same code, same data, same numbers; above 768 px nothing changes (the laptop pages are pixel for pixel the same as before: the eight pages were compared at 1440 px, 0 pixels differ). Before and after screenshots at 390 x 844 and 360 x 800, light and dark: `docs/mockups/mobile-5.2/`.
- **Frame.** A tab bar at the foot of the screen replaces the left rail (5.3: all eight pages in a row that scrolls, no More; see 5.3 below). The top bar keeps the logo mark, the version pill and one **...** menu that holds the saved state, the AI runs left, the colour mode and the guided tour. The version menu (scenario, Work on, Compare with, Start again) opens as a **sheet from the foot of the screen**, with a grab bar and a dimmed page behind it; a tap on the page closes it. The tab bar and the sheets respect the safe area of the phone (`viewport-fit=cover`, `env(safe-area-inset-bottom)`), which keeps them clear of the home indicator (Safari's floating toolbar itself could not be tested without a phone). The (?) tips open as a card above the tab bar, inside the screen. "Best on a laptop or desktop." is shown only on Baseline and Drivers, where the layout is a stacked form.
- **Text.** Long subtitles and notes (the line under a title, chart notes, table notes) sit behind a small **(i)** that opens on a tap (`shell/Fold.tsx`). On a laptop the same text is on the page as before. The four "no official forecast to compare with" lines under the tiles' own note are hidden on a phone; the tile (?) still has them.
- **Tables.** The first column (the row title) stays in view and is **opaque** with a soft edge, so numbers slide under it and never over it. Tips inside table headers and rows are hidden (the card's own (?) has the explanation). Fewer columns first: **P&L** opens on **Summary** (the year's total, the comparison, the variance and its percent) with a **Months** switch; Home's **fiscal-year outlook** opens on **Full year** (last year, the outlook, the change against last year and against the Budget, as percent) with a **By quarter** switch; the Compare table shows the three scenarios beside the title and the other columns by scrolling, with the covenant verdict as Pass or Breach (the "tightest test" detail is on a laptop); the **hiring plan** is one card per department with its twelve months in a grid.
- **Charts.** Full width, 240 to 260 px high, four month names on the axis, no printed amounts, no "FY27 starts" labels, a compact legend, a tooltip that appears on a tap and stays inside the screen (`confine`). The **+1M, +3M, +6M, +12M** chips are two by two. The metric switch scrolls sideways instead of wrapping. The **EBITDA bridge and the cash waterfall are a list**: one row per step, its name, its amount and a floating bar on one scale (`BridgeList`, `bridgeRows()` in `scenarios/model.ts`); the exact-euro table beside it is a laptop part.
- **Publish and Baseline.** The checks stack: the text first, then Comment and Review under it; the four workflow states are a 2 x 2 grid; Submit, Approve as CFO and Publish are three equal buttons in a row. Baseline shows one card per method with its error and its benchmark on one line.
- **How.** One media query in one file, `web/src/mobile.css`, loaded after `styles.css`; outside the query it only hides the parts that exist for a phone (a test checks that). Where the structure differs, not only the look (tab bar, the ... menu, Fold, the bridge list, the Summary/Months switches), a hook `useIsMobile()` (`shell/useIsMobile.ts`, the same 767 px) picks it. The top bar has no blur on a phone: a blur makes the bar the frame of everything fixed inside it, and the sheets must be framed by the screen.
- **Not in this milestone (5.3 did landscape and the costs table).** Drivers (Revenue, Capex, FX), Adjust, Baseline's chart and the Publish history are usable and fit the screen but were not redesigned beyond the rules above.

### 5.3 Mobile, round two (portrait fixes and the phone held sideways)
- **Why.** The owner checked 5.2 on an iPhone, upright and sideways (about 70 screenshots). Upright was much better; the list below was what was still wrong. Held sideways (844 x 390) the site showed the laptop layout with enlarged text.
- **One rule for "a phone".** `(max-width:767px), (max-height:500px) and (pointer:coarse)`: a narrow screen, or a short touch screen. It is the same text in `mobile.css` and in `PHONE_QUERY` (`shell/useIsMobile.ts`), and `mobile.test.ts` checks that. Tablets (taller than 500 px) and laptops are never matched. A second query, `(orientation:landscape) and (max-height:500px) and (pointer:coarse)`, holds only what a phone held sideways needs. `-webkit-text-size-adjust:100%; text-size-adjust:100%` is set on `html` (outside the queries, no effect on a laptop): iOS Safari no longer enlarges text on its own when the phone is turned.
- **Tab bar.** All eight pages in workflow order (Home, Baseline, Drivers, Adjust, Scenarios, Cash, P&L, Publish) in one row that scrolls sideways. The open page is scrolled into view (also when the guided tour highlights a page), and a soft fade at an edge shows that there is more. "More" and its sheet are gone.
- **Pinned first column.** The scroll box of a table no longer has padding of its own on the left; the pinned column carries the padding, is opaque, and has a shadow on its right edge only. So scrolled numbers can no longer show in a strip to its left (Home by quarter, Compare, the P&L, Cash). A test scrolls every such table to the far end and checks the column starts at the very edge, is opaque, and is what a touch just inside the edge hits.
- **Publish.** The four workflow states are one even row of four (the "(you act as CFO)" part of the third is left out on a phone); Submit, Approve and Publish are three equal-height buttons, each label on one line, with "as CFO" as a smaller second line inside Approve.
- **Drivers, Costs by account.** One card per account: its name, the method select and the value (with "last 12 months ..." under it), how it is measured, seasonality and the twelve-month total; group names are section titles; accounts that come from People are small cards with a tag. Nothing is cut at the right.
- **The ... menu.** Saved state, AI runs, **Colour: Auto | Light | Dark** (three plain choices; Auto follows the device) and the guided tour.
- **P&L.** The expand arrow and the row title are on one line (a long title wraps beside the arrow); rows are a little tighter.
- **Held sideways.** The phone layout, not the laptop one. One slim top bar (44 px: logo, version pill, ...) and the same scrolling tab bar at 44 px, together 88 px of the 390, both fixed (the top bar does not hide on scroll). The page keeps clear of the notch (`env(safe-area-inset-left/right)`). Tiles are four to a row, the +1M..+12M chips four across, charts about 60% of the screen height (180 to 320 px), the P&L shows its months and Home's outlook its quarters without a switch, and Compare shows all four cases beside the pinned title.
- **How.** `useIsMobile()` now answers for both orientations; `useIsLandscape()` (`(min-width:560px) and (max-height:500px) and (pointer:coarse)`) is used only where a sideways phone shows the whole table (P&L, Home). The top bar's blur is set only for a laptop-sized screen with a fine pointer or a tall one, so it never frames a sheet on a phone held either way.
- **Laptop unchanged.** The nine laptop pages (Home, Baseline, Drivers, Drivers' Costs, Adjust, Scenarios, Cash, P&L, Publish) at 1440 x 1000, light and dark, were compared before and after: 0 pixels differ. Screenshots before and after (390 x 844 and 844 x 390, light and dark) are in `docs/mockups/mobile-5.3/` (the owner's own phone screenshots are not in the repository).
- **Not tested.** Real iOS Safari (no device here): the text-size fix is tested as present, not as seen; Safari's own toolbars in landscape; Drivers' Revenue, Capex and FX tabs were fitted but not redesigned.

### 5.4 Two fixes: the pinned column in every state, and the colour mode
- **Pinned column.** The first column of a scrolling table is now **opaque in every state**: the opaque card colour is painted first and the highlight is laid on top (`styles.css`, next to the table rules). Before, a hovered row (and a group row, a landed row, the picked account in Costs) painted a translucent colour on the pinned cell, so numbers sliding under it showed through ("Subscription" with "2,358" behind it). It applies on a laptop and on a phone; the phone sheet no longer repeats these rules. `e2e/test_mobile_flow.py::test_a_pinned_cell_is_opaque_in_every_state` hovers rows and checks the pinned cell's computed background is fully opaque, in light and dark, on a phone and a laptop (it fails with the rules removed: the hovered cell was 5% opaque).
- **Colour mode.** A first visit is **dark** whatever the device prefers (the stylesheet is dark unless `data-mode` is `light`, or `system` on a light device, so it is also dark if the first-paint script has not run). The button cycles dark → light → auto → dark; the phone's ... menu shows **Dark | Light | Auto** in that order, default Dark. A saved choice is remembered, Auto too (`fs.theme` = `system`). A visitor who had chosen "follow the device" under 5.1 (no key saved) is now shown dark once, and can pick Auto again. `theme.ts`, `public/theme-init.js`, `index.html` (`color-scheme` hint `dark light`), `styles.css` (the two dark token blocks), `Shell.tsx`.
- **Laptop.** The nine laptop pages at 1440 x 1000, light and dark, were compared with the state before: 17 of 18 are pixel for pixel the same; in Drivers (dark) the text of three group rows in the first column is anti-aliased differently (an opaque background instead of a translucent one; nothing moved, no colour changed).

### 4.11d Power BI fixes and three app fixes
- **4.11e follow-up.** The Forecast source slicer (Full-Year Outlook, Outlook Drivers) is a plain single select with nothing selected (not a strict single select: Desktop then picked and saved the first item). Nothing selected = the latest official version through `Outlook Source Key`.
- **Scenarios, Compare "Fiscal year FY27" is the whole year.** It used to add up the forecast months only (Base EUR 29.5M) while the P&L and Home show the full fiscal year with the actual months (EUR 34.9M). Now the columns hold the actual months of the year (shared by every column; the Budget keeps its own plan for them) plus the forecast months, and the label says "Fiscal year FY27 · 2 actual + 10 forecast months · Oct 26 – Nov 26 and Dec 26 – Sep 27 · same months for all". Revenue, EBITDA and the other P&L lines are the P&L page's figures; free cash flow and interest add the actual months; the lowest cash includes them. The next-12-months view is unchanged.
- **Home on a viewed version.** The fiscal-year table, the chart and the chips use the stored series of the version (`ViewOut.storedSeries`: revenue, EBITDA, ARR, cash, cost of sales, headcount), so Home, the P&L and Power BI's Published versions table agree (for example EUR 35.5M).
- **One period line on the P&L.** The line under the title is the text of the period line only ("Fiscal year FY27: ..."), not the mode name in front of it.
- **Power BI (item 10).** The four tables whose numeric columns lost their decimal type after a Desktop refresh (`AP Invoice`, `AP Invoice Line`, `AP Journal Line`, `Forecast Accuracy`; 18 columns) now set the type in the import query (`Currency.Type`), so "fixed decimal" and "summarize by none" survive a refresh. The report files are kept as Desktop saved them (schema 2.15.0).
- **Power BI (item 2).** `Outlook Source` is ordered officials first (newest first), then visitor versions, then System Base, so the Forecast source slicer of Full-Year Outlook and Outlook Drivers always lists the latest official version first; the default when nothing is chosen was already the latest official.
- **Power BI (item 9).** The comment of the selected version (the latest official one when none is chosen) is shown in full in a wrapped table above the Published versions list on Forecast Versions (`Selected Version Comment`).
- **Power BI (item 3).** The matrices that must not show totals (Scenario comparison, EBITDA sensitivity and the other `totals=False` matrices) have the grand total switched off (`subTotals.rowSubtotals` = false, plus `columnSubtotals` = false when the matrix has columns; the setting Desktop saved), instead of white text on a white row. `build_report.py` writes it.
- **Power BI (item 5): no "vs Budget" on the Forecast Versions tiles.** The tiles are 12-month forecasts of the version, the Budget was compared over the months both share ("11 mo", "10 mo"), a different period from the tile's own figure. The tiles now say only "vs <compared version> +x% (n mo)"; the full-year outlook against the full-year Budget is on the Full-Year Outlook page.

### 4.11c P&L period modes, and a viewed version shows what was published
- **P&L period modes (item 8).** The P&L never mixes periods any more: against the Budget it is one fiscal year (actual months so far, forecast months to September, Outlook FY27 against Budget FY27); against anything else it is the next 12 months. Section 5.7 has the rules. Where the Budget used to be read over "10 of 12 months" beside 12-month figures (the P&L total, its Excel and CSV export, the Board commentary, the Scenarios compare table) it is now either a whole fiscal year or left out with a sentence that says why. The commentary quotes its period ("12 months: 2 actual + 10 forecast").
- **A viewed version shows what it published.** Opening a published version ("Board case · v48") showed the stored inputs recalculated with today's engine, so its revenue could read EUR 36.0M where Power BI's Published versions table says 36.6M. Now:
  - **Home tiles** (revenue, EBITDA, ARR, lowest cash, cash at the end, free cash flow) show the figures stored at publication, read from the views Power BI reads (`GET /view/{target}` returns `storedKpis`). (4.11d: the chart, the chips and the fiscal-year table on Home show the stored series too, `storedSeries`; the line under the title says "as published".)
  - **P&L** shows the stored figures for the scenario the version was published as (`POST /pl` with `version`; the cell detail says "the stored figure of ..., as published"); the Excel and CSV exports hold the same. It is compared only with figures that are stored as well: the Budget, the last official forecast or nothing. Another scenario was never published, so it is recalculated and the line says so.
  - **Cash** keeps recalculating (its waterfall and covenant table need the drivers); its line quotes the stored closing cash and the lowest point as published.
  - **Drivers, Adjustments, Scenarios and the Baseline card** can only recalculate, and say so in their line ("recalculated with today's engine, not the published figures").
  - Only a version made for today's window with every account and month is shown from its stored figures; an older one (made for earlier actual months) is still recalculated and the view bar says so.
- **The view bar writes differences as "−€624,791" / "+€624,791"** (the sign before the euro sign, a real minus), not "€-624,791".

### 4.11b The Baseline card follows the range, and the Work on menu lists every published version
- **Card wording (item 5).** "Your drivers and statistics agree" is now said only when the gap is 3% or less *and* the drivers are inside the 80% range. Subscription EMEA at +1.9% with the range ending below it now reads "plausible: 1.9% above statistics, just above the statistical range but within the 3% line" and the card offers the lever sentence. The Needs-attention rules on Home are unchanged (gap over 3%, months outside the range).
- **Work on menu (item 7).** "Your draft" is shown without "· Draft" (the status is added only when it is Published). Your published versions are one row each, "Board case · v48 (published 11 Dec 2026)", newest first, the newest three and "Show all (n more)". A row opens that version read-only on every page. The list is the visitor's own published versions from `GET /versions`; `GET /view/{n}` (and the export's `version=n`) accept the number of one of the visitor's own published versions, never anybody else's (404 `no_such_version`). `mine` still means the newest one. The view remembered after a reload can be a number too.

### 4.11a Hiring keeps fractions of people and collection follows the measured days (engine 1.2.0)
- **Hiring (item 4 of the pre-release review).** The default hires were `round(budget growth + leavers)` every month. Rounding each month on its own went up for R&D (about 0.55 leavers a month, always rounded to one) and down for the small departments (about 0.3 a month, rounded to none), so R&D ended 4 people above the budget path and Sales, Marketing, Customer Success and the others 2 to 3 below. The default now adds the need up and hires whole people against the running total (`app/defaults.py`), so every department closes within one person of the budget path and a year's hires add up exactly. Part of the remaining gap to FC Dec-26 is a real difference: the budget path hires more than the old sample engine did (R&D 61 to 69 against 61 to 66).
- **Collection (item 6).** The forecast collected 42% of billings after one month and 58% after two (47 days), a number typed into the seed settings; the actuals measure 53 days (`WorkingCapital.DsoDays`, receivables / billings × 30). Receivables hold the whole month's billings plus the share of the month before that is still unpaid, so days = 30 × (1 + second share). The split is now `(2 − DSO/30, DSO/30 − 1)` (`history.collection_split`, kept between 0 and 1), 23% / 77% on today's data. `Collection.Month1Pct` and `Month2Pct` stay in `plan.Setting` and are used only when the measured days are missing. Supplier payment already agreed with its measured days (85/15 = 34.5). The Cash page tag now reads "Customers pay after ~53 days (actuals 53)".
- **Price increase (item 11): the rule stays.** The history shows the bump in both Januaries (expansion about 1.45% of opening ARR against 1.0 to 1.2% in other months, +0.3 to 0.4 points; 3% of one twelfth is 0.25) and nothing in February to December, which is what engine 1.1.0 does. The 12-month expansion rate in the default drivers contains one such bump, so the increase is counted a little twice (about EUR 0.1M of revenue at most in 12 months); the tip on the driver says so. A ramped rule would contradict the history.
- **Engine version 1.2.0.** Official versions say what changed: `official_job.METHOD_CHANGES` holds one phrase per version, and the first official version made by an engine names every change since the last official version ("Method change: price increase on January renewals only; hiring keeps fractions of people; customer collection from measured days."). FC Jan-27 is the first one on 1.2.0, so it carries all three; the sentence is at most 200 characters in total (a test pins it).

### 4.10g2 AI clarifying question, as built
- **When.** If a description can be read in two or three ways that give clearly different numbers ("we hire 20 sales from March": 20 once, or 20 every month from March), the AI does not guess. It fills `question` (one short question, two or three answers) and leaves `changes` and `oneoffs` empty. Most descriptions need no question; the prompt says so.
- **What the page shows.** The box shows the question with the answers as buttons (each shows the button text and, below it, the sentence that will be sent) and "Answering uses 1 AI run." Nothing is proposed and nothing is applied until the answer has been given.
- **The answer is a second request**, through the same route (`POST /ai/scenario` with `clarification` = what the clicked answer says). The same text filter, limits and budget apply, so it costs one more run. The description goes again with the answer in its own `<answer>` marks (data, like `<request>`), and the message says in words written by code that the question was asked and answered.
- **At most one question per request.** Once `clarification` is there, a question from the AI is dropped by code and whatever it proposed is used.
- **Code checks the question like every AI text** (`ai_scenario.asked`): no link, no result words, only figures the visitor typed (plus 12), at most 200 characters, two or three answers with different buttons (at most 60 characters), and each answer's sentence passes the text filter a typed description passes, because it goes back to Claude as the visitor's own words. A question that fails is not shown and the request is translated as it stands.
- **History.** The browser history entry (`fs.aiHistory`, this browser only) holds the question and the button that was clicked (`asked`); the entry shows "Asked a question" until answered, then the outcome of the answer. Opening it reads "You were asked: … You answered: …".
- **No database or Power BI change.** Logs hold counts only (`asked`, `answered`), never the words.

### 4.10g1 AI history and how each change was read, as built
- **History.** The last five AI requests are kept in this browser only (`localStorage` key `fs.aiHistory`, `scenarios/history.ts`), never on the server (FS-51). Each keeps the words, the time, the answer as shown (without the drivers) and the name of the scenario it became. Only an answer that could be read is kept (not "AI is resting"). The list is under the box; a click opens the answer read-only (`Proposal` with `record`); **Clear history** removes it.
- **Read as.** `ai_scenario.apply` writes `read` for every change line from the validated change (`_read`): for hires it says whether the value is for one month or per month and which months, and that the other months stay as in Base; for other drivers set / up or down by / multiplied by; for one-offs one payment, one purchase or one named deal. Code writes it, so no number in it is the AI's. The AI's reason is separate and still passes the checker.
- **After Apply.** The box says that Base is unchanged and which scenario every page still shows, with a "Show on all pages" button (the same as the card's button and the scenario switch in the version menu).
- **Save-first box (from the owner's check of 4.10f).** The lead sentence names the action; the suggested name is free; the note points to Work on.

### 4.10f Draft switching, as built
- **Rule.** The draft being worked on is the one the server holds (all pages, Publish and the checks use it). When it is replaced (opening a saved draft, Start again with…) and it has changes that exist nowhere else (the server's `unsaved` answer of `GET /drafts/saved`), the changes go to one place in this browser, `localStorage` key `fs.parked`, shown under **Work on** as **Unsaved draft**. Clicking it swaps: the draft you are on is set aside in its place when it has changes (otherwise the place is emptied). When the place is already taken and the draft has changes too, the save-first question appears (`switchPlan` in `app/parked.ts`: replace / park / ask).
- **Where the code is.** `app/parked.ts` (pure rules and storage), `DraftProvider` in `app/draft.tsx` (`newVersion(..., park)`, `openParked`, the two-hour check on load), `app/startVersion.tsx` (the choice and the question), `shell/Shell.tsx` (the row and the notice). Swapping in uses the existing endpoints only: a clean draft, then the stored state is saved over it; if that fails the previous draft is put back.
- **New visit.** The browser remembers the time of the last click or key press (`fs.seen`, at most one write in 30 s). A page load more than 2 hours later drops the working draft and the set-aside one (saved drafts stay), starts from the default drivers and says once: "Starting from a clean Base. Your saved drafts are under Work on." (only when something was dropped). Reloads within two hours change nothing.
- **No database change.** The set-aside draft is not in the database; it appears there only after "Save as…".

### 4.10d2 Landings never change the scenario silently, as built
- A landing may not change `ui.selected` ("Scenario shown on every page"), because it is saved with the draft and is what Publish sends. **Covenant items** open Cash with the covenant card on that scenario through its own switch (`view=<scenario>`), and the bar says the global scenario is unchanged. **Other items** that belong to another scenario (e.g. Drivers of Downside) switch it for the visit only: the address carries `back=<previous scenario>`, the bar says so, and it is restored on Close or when the item leaves the address (`useRestoreScenario` in `shell/landing.tsx`). The pure rule is `landingTarget` in `shell/target.ts`; Home and the Publish check links both use `useGoTo`.

### 4.10d Needs attention landings, as built
- **A click lands on the place, with a bar that says why.** The address carries the item (`flag=<item id>`) and, where it applies, the place (`field`, `acc`, `at`, `cell`), so a reload or a copied link lands the same way. The bar (`shell/landing.tsx`) shows the item's sentence as it reads now, with a **Close** button that removes the bar and the marks; when the problem has been fixed it says "This is no longer flagged".
- **The seven rules:** *Covenant breach* → Cash, with that scenario selected; the covenant card is scrolled into view, the breaching quarters are marked and named in the bar. *Overlap* → Adjustments; the rows that meet on that account and month are marked and the first is scrolled to. *Unusual driver* → Drivers, that region and scenario; the churn, expansion or contraction field is marked. *Actuals miss* → Drivers, that region's new-business block (the P&L has no region view, so it no longer points there). *Statistical range* → P&L: every quarter is unfolded, the table is scrolled to the first flagged month with the month before it next to the fixed label column, that month's cell detail is open, flagged months are marked, and the bar lists them as links ("4 forecast months are outside the statistical range: Mar 27 · Apr 27 · …"). *Gap* → Baseline, the gap card. *Fallback* → Baseline, the run log opens and the series that used a fallback are marked.
- **Server:** the targets of three rules gained the exact place (`field` for a driver and for the actuals miss, `acc` and `at` for an overlap); nothing else changed in the rules. Publish checks use the same address builder and are unchanged.
- **No database change.**

### 4.10b Home structure, as built
- **Three sections of the same level**, each with a title and one line under it: **Next 12 months forecast · Dec 26 – Nov 27** (tiles and chart); **Fiscal year FY27 outlook · Oct 26 – Sep 27 (2 actual + 10 forecast months)** (the quarter table); **Needs attention**. The progress bar and "Continue" sit above them, not inside the first one. The months, the fiscal year and the counts all come from the as-of month.
- **First subtitle** names the scenario and what the changes are measured against: "Base scenario · compared with FC Dec-26, the latest official forecast (published 2 Dec 2026) for the same 12 months". When the latest official forecast covers other months it says so and that there is nothing to compare with; when it is the version on screen, or none exists, it says that.
- **Balances are dated.** The fiscal-year subtitle says revenue and EBITDA are totals for the year and ARR, headcount and cash are balances at Sep 27; under the table a line gives the end-of-year figures ("End of FY27 (Sep 27): ARR … · Headcount … · Cash …") and says which date each year's balances have. Every figure is one the table already computes.
- **No API or database change.**

### 4.10c read-only view polish, as built
- **The bar says what the pages do.** It names the scenario shown and the comparison: the last official forecast is compared with the Budget only; your own published version is compared with the last official forecast (named) and the Budget.
- **Inputs look read-only, not only refuse a change.** While a version is viewed, or the draft itself is published, the Drivers inputs and the Adjust buttons are switched off (greyed), with a line saying why and how to go on (`useLocked` in `app/draft.tsx`). The Baseline page keeps its own treatment until 4.10e2.
- **The view survives a reload** (this browser tab only, `sessionStorage`; a new visit starts on the draft). If the version cannot be shown any more, one message says so and you are back on your draft.
- **A last official forecast that cannot be viewed is a switched-off row** under Compare with, with "viewable from FC Jan-27" (the name is the month after the draft's first month, from the as-of month) and a tooltip. `GET /context` carries `lastPublished.viewable` and `viewableFrom`; the server looks at the version's inputs once per version and remembers the answer. When FC Jan-27 exists the row becomes a button by itself.
- **No database change.** One new pair of fields on `/context` (the OpenAPI file and the browser types were regenerated).

### 4.9c Power BI version slicers, as built
- Power BI side only (nothing in the app or the database changed). The Version list on "Forecast Versions" is grouped (Latest official, Earlier official forecasts, Visitor versions) and a chosen version is compared by default with its previous official forecast, as the app's Compare with does for the last official forecast. Details and tests: DATA_PLATFORM.md (milestone 2.2, "Milestone 4.9c") and PROGRESS.md (2026-12-14).

## 11. Differences between the mockup and the real app (approved unless the owner objects)
1. "Re-run" on Baseline → **Show run log** (the statistics run as a nightly job).
2. "Final forecast uses: Business drivers / Statistics" → **Align drivers to statistics** (keeps the ARR bridge
   consistent).
3. Version names follow the first forecast month, the month after as-of (as-of Sep-26 gives `FC Oct-26`). The mockup's names are examples.
4. The 5 seeded adjustments and 2 named deals in the mockup are examples. A new visitor draft starts clean, from
   defaults derived from actuals.
5. The mockup's company calibration (ARR €23M at the start) is replaced by the database's numbers (ARR about €28M at
   Sep 2026).

6. **Fiscal quarters (changed twice: the 4.1b closeout, then the quarter-grouping follow-up; the rolling 3-month blocks of the first 4.1b build are gone).** The quarter columns of the P&L, the Home table and the Excel file are fiscal quarters: fiscal year October to September, named after the year it ends in, Q1 = October to December, labelled like Power BI (`FY27 Q1`, from `rpt.Date`). The 24 months (12 actual, then 12 forecast) are grouped by fiscal quarter **across** the actual/forecast boundary, with one rule for all three places (item 18). A quarter total always equals the sum of its months (unit tests in the API, the Excel file and the web). Fold keys are the group's position on the 24-month timeline (`G0`.. `G8`), and `A` / `F` fold a whole side.
7. **Budget covers 10 of the 12 window months** in the database. Variance and compare use only the covered months and say so in the column label; product rows have no compare.
8. **Anomaly dots and the statistical range (4.2a: live).** They follow the latest baseline run (section 10, 4.2a notes). Until a run exists for the current as-of month the History tab says so and no number is invented.
9. **Version name and window come from the database.** The first version is `FC Dec-26` and the window Dec 26 – Nov 27 (the mockup shows Oct-26 – Sep-27). The visitor's draft is stored as `FC Dec-26` too, which is also the name of the last published version, so the pages call the draft **"Your draft"** (item 17).
10. **"Start again with…"** (called "New version from…" until 4.9b) offers the default drivers, the last published (official) version and, once you have published, your own version (4.7). Official versions are made with the default drivers, so the first two usually give the same numbers.
11. **Omitted until later:** Print/PDF export item. The AI counter in the top bar is live (4.8) and says why when there are no runs.
12. **Guided tour steps** count only pages that are built (only P&L at 4.1b, so Home shows "0 of 7"); "Continue" goes to the first undone step.
13. **Cell detail** is a card below the table with tabs, not a floating panel.
14. **Needs attention shows live items only**; the mockup's seeded examples are not shown.
15. **Home fiscal-year table (changed in the closeout, the quarter-grouping follow-up and the fiscal-year follow-up).** Titled "FY26 actual vs FY27 outlook" (the years come from the data). Columns: the previous fiscal year by quarter (FY26 Q1 to Q4, actual) | the current year by quarter (FY27 Q1 (2A + 1F), then Q2 to Q4, forecast) | **FY26 total | FY27 outlook | FY27 vs FY26 | FY27 vs Budget**. Every column is a complete fiscal quarter or year; the FY27 outlook is the sum of its four quarter columns (revenue and EBITDA) and is the same basis as the Power BI "FY outlook evolution" chart: actual months of the year up to the as-of month plus the forecast months to the year end (item 18). A group-header row says "Actual quarters | Current quarter | Forecast quarters | Full year" (no current quarter when the as-of month is a September: the closed year is then FY(n) actual against FY(n+1) forecast). Actual quarters are shaded, the current quarter is not shaded (a shade would reach its forecast month); it is marked by thin lines on both sides, its `2A + 1F` tag and a tooltip naming its actual and forecast months. Rows: revenue, gross margin, EBITDA, EBITDA margin, ARR, headcount, cash. Flows are summed, ARR, headcount and cash are the value of the last month of the period (for the current quarter the Dec 26 forecast value), margins are recomputed from the sums. Each comparison has two separate columns, the amount and the per cent (points for margins, with no per cent; end against end for balances); "FY27 vs Budget" uses the full-year Budget of the same year (Budget ARR, headcount and cash at the year end) and shows a dash for a row the Budget has no value for. **Where the months come from.** The window of the rest of the app stays 12 actual + 12 forecast months. The API (`/context`, field `fyLead`, read from `demo` with the same rules as the other actuals) adds the actual months of the previous fiscal year that the window does not hold (Oct 25 and Nov 25 as of Nov-26; none as of Sep-26), counted from the as-of month, never typed. If the database lacks one of them, the table says so instead of showing a wrong total. The table is only as wide as its columns need (not stretched to the card); every header sits right above its numbers, with the tooltip icon to the left of the label; Needs attention sits below it (12 columns do not fit beside it).
16. **Chart legend and line styles (closeout).** The names come from the data: `Your draft · <selected scenario>` (blue, dashed), `Last published · <the real last published version>` (purple, width 2, dash-dot), `Budget <fiscal year of the last budget month>` (grey, solid, for example `Budget FY27`) and `Actual` (black, solid). The legend is drawn by the page, not by the chart library, so each icon shows the dash of its line (one definition, `LINE_STYLE` in `web/src/home/model.ts`, feeds both); a click shows or hides a line. Data labels sit at the fiscal quarter ends (Dec, Mar, Jun, Sep), the same quarters as the Home table (the quarter that holds the last actual month has its label on its last month, a forecast month).
17. **Name of the draft (closeout).** The draft is called **"Your draft"** in the top-bar version pill (`Your draft · Base · Draft`), the version popover, the chart legend and the Excel header and Notes sheet. `FC Dec-26` means only the published version (the popover lists it as `FC Dec-26 · last published`). The stored name in `plan.ForecastVersion` is unchanged (`FC <first forecast month>`, DATA_CONTRACT); `/context` returns it as `draftName` and the page label as `draftLabel` (one constant, `drafts.DRAFT_LABEL`). When publishing arrives (4.7) the published copy gets its own name.
18. **One quarter-grouping rule for Home, P&L and Excel (quarter-grouping follow-up, owner decision).** Take the 24 months in order and group them by fiscal quarter, across the actual/forecast boundary. (a) A quarter that holds both actual and forecast months is ONE quarter, labelled `FY27 Q1 (2A + 1F)`; the A and F counts come from the month lists (the as-of month), never from a fixed number (as of Oct-26 it reads `(1A + 2F)`; when the window is aligned with the fiscal year there is no such quarter). (b) A quarter with fewer than 3 months only because of the window edge keeps `(1 of 3 months)` / `(2 of 3 months)`; whole quarters carry no note. (c) Home shows only complete quarters, now as the fiscal-year table of item 15 (the previous and the current fiscal year by quarter, with the current quarter as the only mixed one). (d) The P&L keeps its 24 month columns (actual shaded, forecast plain); the quarter header spans the boundary (FY27 Q1 covers Oct 26 and Nov 26 actual and Dec 26 forecast, the months shaded as they are); folding it gives one `Σ` column `FY27 Q1 (2A + 1F)`, not shaded. All months of an edge stub stay visible, and the stub can still be folded. (e) The side folds stay (`A`, `F`): a folded side absorbs all its 12 months into one `Σ` column and wins over a quarter fold; a quarter that a folded side only partly absorbs (the current quarter) shows its remaining months and has no fold button of its own; every month is in exactly one column. (f) Compare-with-Budget is one trailing block over the 12 forecast months, not per quarter, so it does not depend on the grouping. (g) Excel uses the same groups and labels: each group is its months (outline level 1) and its total on the right (level 0); the current quarter is one group; the year totals are two plain trailing columns, "Actual 12 months" and "Forecast 12 months" (no year-level outline); a side folded on the screen is written as hidden columns, and a quarter that the fold only partly absorbs loses its total column, as on the screen. One function in the API (`plview.fiscal_groups`, used by the Excel export) and one in the web (`fiscal.ts` `fiscalGroups`), tested with the same cases.
18. **Line under the chart (closeout).** One sentence built from the data: `Purple = the last official forecast (published <date>, actuals to <month>). Blue = your draft. Budget ends at the fiscal year end (<month>).` The publish date and the as-of month come from the last published version, the budget end from the last month the budget has a value for.
19. **Baseline schedule (4.2a, owner decision).** Daily at 04:00 UTC (05:00 CET, 06:00 CEST) instead of 02:00 CET: the monthly roll runs at 03:00 UTC on the 1st, so at 02:00 CET the Baseline would be a day behind every new as-of month. Container Apps cron is in UTC, so the local time shifts by one hour in summer. A night with unchanged actuals writes nothing.
20. **Two approximations (4.2a, owner decision): MASE and the ensemble band.** See section 10, 4.2a notes: MASE is the test-period error against the Naive benchmark (the last month repeated), not the textbook MASE; the ensemble's 80% band is the mean of three bands, not a statistical interval.
21. **History length (4.2a, owner decision).** The job uses all months of history (at most 36), not a fixed 24, so the backtest trains on 20 months today. Seasonal methods are weaker on 20 months; the run records per method how many series really fitted a yearly seasonal model and how many fell back.
22. **P&L History tab, rows without a statistical forecast (owner remark 2026-12-08, built in 4.2b).** A row that is not one of the baseline series (payroll, for example) says "no statistical forecast for this account (not one of the baseline series)". The "not available yet" text stays only for a row whose series exists but has no run for the current month.
23. **Acknowledged items on Home (owner remark 2026-12-08, built in 4.2b).** An acknowledged item must not simply vanish: a small line under Needs attention, "N acknowledged · show", lists each acknowledged item with its comment and an **Undo**. Acknowledgements stay in the draft as now. The Publish page (4.3) lists them too. An item whose issue has gone stays listed as "no longer applies"; if its wording changed, the old and the new sentence both show.
24. **Baseline gap card and Align (4.2b; covenant line and the legend in the follow-ups).** The card has the range and bias sentences and the align preview with the "implausible assumption" mark; the mockup has none of these (section 10, 4.2b notes).
25. **Drivers, KPI strip (4.3a, owner decision).** The fourth tile is **Cash at <last month>** with the lowest cash point under it (the mockup shows only the lowest point).
26. **Drivers, Revenue tab (4.3a).** An **All regions** summary table; **Named deals** are shown for every method, not only for the pipeline method (owner decision: they count on top of any method); the seasonality row sits under the new-business card and shows for the run-rate method (the only one that uses it); the open-deals table says which deals are counted. Retention is the title of the right card (the mockup says "Existing customers").
27. **Drivers, every input has a (?) and its last-12-month or company value in grey** (the mockup has few of both). The new-business tooltip says what the engine does: a signing counts half a month of revenue in its month.
28. **Drivers, charts (4.3a).** A page-drawn legend with every series on by default, a **Today** line at the last actual month, and a y-axis from zero (the region's bars start at zero).
29. **Drivers, People tab (4.3a).** The output also shows hires and leavers, and payroll is by P&L account (the mockup groups by department). The mockup has no utilisation-seasonality editor and neither does the app.
30. **Drivers, Costs tab (4.3b).** Payroll accounts are listed with the others, read-only; the function is a group heading, not a column; the value has its last-12-month figure in grey. The seasonality row is under the table, as in the mockup.
31. **Drivers, FX tab (4.3b, owner decision).** The reference for the currency effect is the last actual rate (not the mockup's 1.080); the Budget rate is one read-only line, from a company setting. The effect is split into revenue, hosting and other costs that follow revenue, so the lines add up from EBITDA at constant currency to EBITDA.
32. **Drivers, one-offs and projects (4.3b).** As in the mockup, an amount above zero and a description are required.
33. **Notice after a monthly roll (4.3b).** The mockup has none.
34. **ARR and exchange rates (4.3 follow-up, 2026-12-10).** The ARR tiles on Home and Drivers and the FX tab say "ARR at the last actual rate"; the mockup does not.
35. **Adjust, list (4.4).** Edit as well as delete (with Undo), a total line under the list (the mockup puts the total in the subtitle), full euro amounts, and the months an overlap shares.
36. **Adjust, form (4.4).** The preview shows all 12 months with one decimal in € thousands (the mockup shows only the changed months) and warns about other adjustments of the same account; Cancel; "Where" is called a label.
37. **Scenarios, AI (4.5).** No "Describe a scenario" box and no AI scenarios until 4.8; the bridge sentence is written by code, without the "figures verified" mark.
38. **Scenarios, chart (4.5).** It also draws Last published, and shows the same 12 actual + 12 forecast months as Home.
39. **Scenarios, compare (4.5, owner decision).** The switch **Next 12 months / Same months for all**, Budget marked with its months, free cash flow in three rows, the tightest covenant test, and costs under their own headings.
40. **Scenarios, bridge (4.5).** Subscription and usage are separate steps, non-payroll is one step per function, and a table in whole euros sits beside the chart (under it on a narrow screen).
41. **Cash, KPIs (4.6, owner decision).** Six: cash today, lowest cash, cash at the end, free cash flow before interest, cash conversion, headroom over minimum liquidity. Capex is not a tile (it is in the table, the waterfall and Drivers).
42. **Cash, chart (4.6).** Lines like the other time charts, every scenario, Last published, Budget and the minimum liquidity (the mockup: bars of one scenario).
43. **Cash, layout (4.6).** Chart and waterfall are full width, one under the other; the waterfall has a table in whole euros beside it.
44. **Cash, covenants (4.6).** Columns are the test dates and rows the tests, with the limit of each quarter and a headroom row (the mockup: one row per quarter and one flat limit).
45. **Cash, tags and download (4.6).** The customer tag shows the gap to actuals; there is a **Download Excel** button.
46. **Publish, checks (4.7).** One row per thing to settle, with **Comment** and **Review**; a covenant breach needs a comment before publishing (the mockup says it is information and does not block; section 5.8 wins).
47. **Publish, figures and dialog (4.7).** A card "What you are about to publish" with both free cash flow figures; the dialog is a window over the page with name, scenario, comment and nickname (the mockup: a small card with two buttons).
48. **Publish, scenario in the dialog (4.7).** Choosing a scenario there selects it for the whole app, so the checks are always the checks of what would be published.
49. **Publish, History tab (4.7).** A table of official and own versions (the mockup also lists your draft and the Budget); **Compare** opens below the table (the mockup jumps to P&L).
50. **Top bar on a phone (4.7).** The version name, the word next to the save icon and the round visitor mark are hidden, so "Downside · Published" fits.
51. **Publish, Accuracy tab (4.7).** No version list: always the latest official version with three actual months, with a switch for revenue, EBITDA and ARR. No separate line for AI adjustments (official versions have none). Naive is the last actual month repeated (section 4.9), not "last year".
