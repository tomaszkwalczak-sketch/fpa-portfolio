# Budget that runs past the last actual month: measure review and proposed fix (milestone 2.1)

Status: **applied in milestone 2.1 (owner-approved 2026-11-30).** The measures below are changed as described; the result is in `docs/PROGRESS.md`.
Differences from the proposal: none in the DAX. Applied: 24 measures edited, 4 hidden helpers, 7 text measures, 7 descriptions.

## The situation
Since milestone 1.4, `Budget` covers the whole fiscal year (Oct-Sep) of the as-of month. On `FinanceHub` (as-of Oct 2026) there is Budget
for Oct-26 to Sep-27, but Actual ends at Oct-26. In the legacy data Budget and Actual always ended in the same month.

The six pages that carry the hidden page filter `Period Type = Actual` (Executive, P&L, Revenue & SaaS, Cost, Region tooltip, Account detail) are
**not affected**: every date those pages see has an actual. The **Forecasting & Scenarios** page has no such filter, and neither will the new
Forecast Versions page (2.2) nor any visual a user builds.

## What goes wrong today (measured on `FinanceHub`, as-of Oct-26)
| Selection | Measure | Today | Why it is wrong |
|---|---|---|---|
| Year 2026 (actual Jan-Oct, budget Jan-Dec) | `Revenue variance to budget` | -6,246,438 (-20.1%) | 10 months of actual against 12 months of budget |
| Year 2026 | `Revenue variance to budget (ytd)`, `Revenue (ytd) vs budget label` | -6,246,438 / "▼ 20.1% vs budget" | `DATESYTD` runs to Dec, so the budget has 2 extra months |
| No date filter | `Revenue variance to budget` | -35,557,763 | actual 54.9M against budget 90.4M (25 months against 36) |
| Mar-27 (no actual) | `Cash Balance vs budget label` | "▼ 100.0% vs budget" | a blank actual minus the budget is minus the budget |
| Mar-27 | `Headcount vs budget label` | "▼ 192 vs budget" | same cause |
| Year 2027 (no actual) | `Revenue (ytd budget)` | 28,530,303 | correct as a plan figure, but it sits next to a blank actual |
| Oct-26 (last actual) | all of the above | correct (-2.4%) | the months match |

## Two groups, as decided
**Full-year (never capped).** The plan itself: every plain `(budget)` measure keeps showing the whole fiscal-year budget wherever it is plotted or
totalled, and a future full-year outlook (actual YTD + forecast for the remaining months) is compared with the **full** Oct-Sep budget.
Nothing in this group changes.

**Capped (actual-vs-budget only).** A comparison with actuals uses only the budget months that have an actual ("comparable budget").
Rule: add `KEEPFILTERS('Date'[Period Type] = "Actual")` to the budget lookup **inside** the measure.

Why inside, and not around the whole measure: the cap must not move the anchor that `DATESYTD`, `DATESMTD` and `MAX('Date'[Date])` use.
If the whole measure were wrapped, "all dates" would anchor at the last actual month instead of Sep-27, and several values at the seed as-of would
change. Added next to `DATESYTD(...)` in the same `CALCULATE`, the cap only removes budget months after the last actual. At the seed as-of there
are none, so every baseline value stays identical (to be proven by running the regression again).

### Group A: plain budget, full-year, unchanged (21)
`ARR (budget)`, `Budget Amount`, `Cash Balance (budget)`, `Cost of Goods Sold (budget)`, `EBITDA (budget)`, `EBITDA Margin (budget) (%)`, `Free Cash Flow (budget)`, `General and Administrative Expense (budget)`, `Gross Margin (budget) (%)`, `Gross Profit (budget)`, `Headcount (budget)`, `MRR (budget)`, `Net New ARR (budget)`, `New Business ARR (budget)`, `Operating Expenses (budget)`, `P&L Budget`, `Payroll Expense (budget)`, `Research and Development Expense (budget)`, `Revenue (budget)`, `Sales and Marketing Expense (budget)`, `Total Costs (budget)`

### Group B: year-to-date and basis budget, capped (16; 13 edited, 3 inherit)
Edited: `Cost of Goods Sold (ytd budget)`, `EBITDA (ytd budget)`, `Free Cash Flow (ytd budget)`, `General and Administrative Expense (ytd budget)`, `Gross Profit (ytd budget)`, `Net New ARR (ytd budget)`, `Operating Expenses (ytd budget)`, `P&L Basis Budget`, `Payroll Expense (ytd budget)`, `Research and Development Expense (ytd budget)`, `Revenue (ytd budget)`, `Sales and Marketing Expense (ytd budget)`, `Total Costs (ytd budget)`

Inherit the fix (built from the above): `Gross Margin (ytd budget) (%)`, `EBITDA Margin (ytd budget) (%)`, `P&L YTD Budget`

### Group C: variances to budget (25; 8 edited, 3 already safe, 14 inherit)
Edited (they use the comparable budget; the percentage measures divide by it too): `Revenue variance to budget`, `Revenue variance to budget (%)`, `Gross Profit variance to budget`, `Gross Profit variance to budget (%)`, `EBITDA variance to budget`, `EBITDA variance to budget (%)`, `P&L Variance`, `P&L Variance (%)`

Already safe (point-in-time, and they return blank when the actual is blank): `ARR variance to budget`, `ARR variance to budget (%)`, `Cash Balance variance to budget`

Inherit group B (ytd, margin pp, P&L YTD and P&L basis variances): `EBITDA Margin variance to budget (ytd) (pp)`, `EBITDA variance to budget (ytd)`, `EBITDA variance to budget (ytd) (%)`, `Gross Margin variance to budget (ytd) (pp)`, `Operating Expenses variance to budget (ytd)`, `Operating Expenses variance to budget (ytd) (%)`, `P&L Basis Variance`, `P&L Basis Variance (%)`, `P&L YTD Variance`, `P&L YTD Variance (%)`, `Revenue variance to budget (ytd)`, `Revenue variance to budget (ytd) (%)`, `Total Costs variance to budget (ytd)`, `Total Costs variance to budget (ytd) (%)`

### Group E: "vs budget" labels and colours (18; 3 edited, 15 inherit)
Edited (they compute actual minus budget themselves): `Cash Balance vs budget label`, `Headcount vs budget label`, `ARR vs budget label`

Inherit (labels that call the ytd variances, and the colour measures that read the label): `ARR vs budget color`, `Cash Balance vs budget color`, `Cost variance color (ytd)`, `EBITDA (ytd) vs budget color`, `EBITDA (ytd) vs budget label`, `EBITDA Margin (ytd) vs budget color`, `EBITDA Margin (ytd) vs budget label`, `Gross Margin (ytd) vs budget color`, `Gross Margin (ytd) vs budget label`, `Net New ARR (ytd) vs budget color`, `Net New ARR (ytd) vs budget label`, `Revenue (ytd) vs budget color`, `Revenue (ytd) vs budget label`, `Total Costs (ytd) vs budget color`, `Total Costs (ytd) vs budget label`

**Edited in total: 13 + 8 + 3 = 24 measures, plus 4 new hidden helpers.**

## Before and after DAX
New hidden helper, one per base measure (Revenue, Gross Profit, EBITDA and P&L Budget): the budget of the months that have an actual.
```dax
-- NEW  Revenue (budget comparable)
CALCULATE([Revenue (budget)], KEEPFILTERS('Date'[Period Type] = "Actual"))
```

**B. YTD budget** (12 measures, the same pattern: Revenue, COGS, Gross Profit, S&M, R&D, G&A, Opex, EBITDA, Payroll, Total Costs, Free Cash Flow, Net New ARR)
```dax
-- BEFORE  Revenue (ytd budget)
CALCULATE([Revenue (budget)], DATESYTD('Date'[Date]))
-- AFTER
CALCULATE([Revenue (budget)], DATESYTD('Date'[Date]), KEEPFILTERS('Date'[Period Type] = "Actual"))
```

**B. P&L Basis Budget** (the cap goes into all four branches)
```dax
-- BEFORE
VAR b = [P&L Basis] RETURN SWITCH(b,
  "Month to date", CALCULATE([P&L Budget], DATESMTD('Date'[Date])),
  "Quarter to date", CALCULATE([P&L Budget], DATESQTD('Date'[Date])),
  "Rolling 12 months", CALCULATE([P&L Budget], DATESINPERIOD('Date'[Date], MAX('Date'[Date]), -12, MONTH)),
  CALCULATE([P&L Budget], DATESYTD('Date'[Date])))
-- AFTER: the same, with  , KEEPFILTERS('Date'[Period Type] = "Actual")  as the last argument of each CALCULATE
```

**C. Variances** (Revenue, Gross Profit, EBITDA; the (%) measures divide by the comparable budget)
```dax
-- BEFORE  Revenue variance to budget
IF(ISBLANK([Revenue (budget)]) || ISBLANK([Revenue]), BLANK(), [Revenue] - [Revenue (budget)])
-- AFTER
IF(ISBLANK([Revenue (budget comparable)]) || ISBLANK([Revenue]), BLANK(), [Revenue] - [Revenue (budget comparable)])

-- BEFORE  Revenue variance to budget (%)
DIVIDE([Revenue variance to budget], [Revenue (budget)])
-- AFTER
DIVIDE([Revenue variance to budget], [Revenue (budget comparable)])
```
`P&L Variance` and `P&L Variance (%)` change the same way, with `[P&L Budget]` replaced by `[P&L Budget (comparable)]`.

**E. Point-in-time labels** (a blank actual must not become "100% below budget"; the text for that case is new, every other text is unchanged)
```dax
-- BEFORE  Cash Balance vs budget label
VAR a = [Cash Balance] VAR b = [Cash Balance (budget)] VAR v = DIVIDE(a - b, b)
RETURN IF(ISBLANK(v), "no budget", IF(v >= 0, "▲ ", "▼ ") & FORMAT(ABS(v), "0.0%") & " vs budget")
-- AFTER
VAR a = [Cash Balance] VAR b = [Cash Balance (budget)] VAR v = DIVIDE(a - b, b)
RETURN IF(ISBLANK(b), "no budget", IF(ISBLANK(a), "no actual yet", IF(v >= 0, "▲ ", "▼ ") & FORMAT(ABS(v), "0.0%") & " vs budget"))

-- BEFORE  Headcount vs budget label
VAR d = [Headcount] - [Headcount (budget)] RETURN IF(ISBLANK([Headcount (budget)]), "no budget", IF(d >= 0, "▲ ", "▼ ") & FORMAT(ABS(d), "0") & " vs budget")
-- AFTER
VAR d = [Headcount] - [Headcount (budget)] RETURN IF(ISBLANK([Headcount (budget)]), "no budget", IF(ISBLANK([Headcount]), "no actual yet", IF(d >= 0, "▲ ", "▼ ") & FORMAT(ABS(d), "0") & " vs budget"))

-- BEFORE  ARR vs budget label
VAR v = [ARR variance to budget (%)] RETURN IF(ISBLANK(v), "no budget", IF(v >= 0, "▲ ", "▼ ") & FORMAT(ABS(v), "0.0%") & " vs budget")
-- AFTER
VAR v = [ARR variance to budget (%)] RETURN IF(ISBLANK(v), IF(ISBLANK([ARR (budget)]), "no budget", "no actual yet"), IF(v >= 0, "▲ ", "▼ ") & FORMAT(ABS(v), "0.0%") & " vs budget")
```
The point-in-time budget measures (`Cash Balance (budget)`, `ARR (budget)`, `Headcount (budget)`) are **not** capped: they read the same date as the
actual, so a blank actual is the only case to guard.

## Expected result after the fix (figures from SQL on `FinanceHub`)
| Selection | Measure | Before | After |
|---|---|---|---|
| Year 2026 | `Revenue variance to budget` | -6,246,438 (-20.1%) | -610,495 (-2.4%): actual Jan-Oct against budget Jan-Oct |
| Year 2026 | `Revenue (ytd) vs budget label` | "▼ 20.1% vs budget" | "▼ 2.4% vs budget" (the same as Oct-26 year to date) |
| No date filter | `Revenue variance to budget` | -35,557,763 | -1,391,516 (-2.5%): actual against the budget of the same 25 months |
| Mar-27 | `Cash Balance vs budget label` | "▼ 100.0% vs budget" | "no actual yet" |
| Mar-27 | `Headcount vs budget label` | "▼ 192 vs budget" | "no actual yet" |
| Year 2027 | `Revenue (ytd budget)` | 28,530,303 | blank (no month with an actual) |
| Forecasting page | Revenue (budget) and Cash Balance (budget) lines | Oct-26 to Sep-27 plotted | **unchanged** (full-year group) |

## Not in this fix (for 2.2 or later)
No existing measure compares a **full-year outlook** with the full fiscal-year budget. When it is built it must use the uncapped `(budget)` measures
and Oct-Sep boundaries. The Date table has calendar years only (no fiscal-year column), so a fiscal-year column is the first thing to add.

## Dynamic "Sep 2026" and "Sep 2027" text (owner decision 3)
| Today | Proposal |
|---|---|
| `ARR at forecast horizon vs today label` and `Cash Balance at forecast horizon vs today label` end in the literal " vs Sep 2026" | `" vs " & [Actuals Through]` (gives "Sep 2026" at the seed as-of: identical text) |
| Forecast page subtitle "Twelve-month outlook (Oct 2026 - Sep 2027) ..." (generated text) | new measure `Forecast Horizon Label`, shown through a card bound to it (first forecast month = as-of + 1, last = as-of + 12, both read from `Date[Year Month]`) |
| Tile labels "ARR · SEP 2027", "CASH · SEP 2027" and the chart subtitle "actual to Sep 2026, forecast from Oct 2026" | the same measure family (`Forecast End Label`, `Actual End Label`) bound to the visual titles |
| Descriptions that name Sep 2026 or Sep 2027 (about 14 measures, the Date table, the model) | reworded without month names ("last actual month", "end of the 12-month forecast horizon"). A description is static text, so it cannot be dynamic |
