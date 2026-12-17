# Fiscal year (October to September) and fiscal year-to-date (milestone 2.2)

Status: **done and owner-approved (2026-11-30).** The fiscal year is October to September, named after the year it ends in (Oct-26 to Sep-27 is FY27).

## What changed
- `rpt.Date` has seven additive columns (migration V013): FiscalYear, FiscalYearSort, FiscalYearStart, FiscalQuarter, FiscalYearQuarter, FiscalYearQuarterSort, FiscalMonthNumber.
- Every year-to-date measure (30 measures) now runs from 1 October: `DATESYTD(...)` became `DATESBETWEEN('Date'[Date], [Fiscal Year Start Date], [Selection End Date])`.
  Two hidden helpers return a date far in the future for an empty selection, so an empty selection gives an empty window (`DATESBETWEEN` with blank dates returns every date).
  No culture-dependent year-end string is used. Quarter-to-date is unchanged: fiscal quarters hold the same months as calendar quarters.
- `(ytd ly)` measures compare with the **prior fiscal** year to date (one year back, from 1 October), checked in DAX against SQL for Mar-26 (11,157,406.46) and Oct-25 (1,802,445.75).
- The Year slicers use Fiscal Year (FY25 to FY27) and the quarter axes use Fiscal Year Quarter (FY25 Q1 ...). The calendar columns Year and Year Quarter stay in the model, hidden
  (the legacy label "FY2024 Q4" for Oct-Dec 2024 contradicts the fiscal naming: that quarter is FY25 Q1).
- Labels: a YTD label without an actual says "no actual yet" (not "no budget"); `ARR vs last year label` says "no actual yet" for a blank actual; the forecast-horizon labels say
  "no forecast" or "no actual yet" instead of "▼ 100.0%".

## Regression result
Against the legacy baseline, at the seed as-of (`FinanceHub_seed` with samples): **every value of every measure outside the YTD family is identical** (0 differences). 78 of the 89 measures that are allowed
to change did change (the others only matter when a P&L line is selected). Text measures also differ by the culture (decimal comma vs point), which is listed separately. The new reference is `tests/baseline_fiscal.json`;
`tests/compare_fiscal.md` and `tests/fiscal_changes.md` hold every difference; `tests/expected_changes_fiscal.json` is the allow-list (the changed measures and everything that depends on them).

### Five key tiles at the seed as-of (Sep 2026): calendar YTD (legacy) against fiscal YTD
| Measure | Before (Jan-Sep 2026) | After (Oct 2025 - Sep 2026) | Change |
|---|---|---|---|
| `Revenue (ytd)` | 22,145,161.83 | 28,767,434.86 | +29.9% |
| `EBITDA (ytd)` | 2,042,841.95 | 2,502,220.59 | +22.5% |
| `EBITDA Margin (ytd) (%)` | 9.22% | 8.70% | -5.7% |
| `Total Costs (ytd)` | 20,102,319.88 | 26,265,214.27 | +30.7% |
| `Revenue (ytd ly)` | 17,961,959.87 | 23,419,013.97 | +30.4% |
| `Net New ARR (ytd)` | 3,980,179.00 | 5,295,497.00 | +33.0% |
| `Revenue (ytd budget)` | 22,689,791.56 | 29,502,529.94 | +30.0% |

All "after" figures equal SQL to the cent (revenue 28,767,434.86, costs 26,265,214.27, EBITDA 2,502,220.59, FY25 revenue 23,419,013.97 for `(ytd ly)`, FY26 budget revenue 29,502,529.94, net new ARR 5,295,497).
On the working database (as-of Oct-26) fiscal YTD revenue is the one month Oct-26 (2,681,274.40); the calendar YTD would have been 24,826,436.23.

## Every changed measure (78)
**YTD measures rewritten (30):** `Capital Expenditure (ytd)`, `Cost of Goods Sold (ytd budget)`, `Cost of Goods Sold (ytd)`, `EBITDA (ytd budget)`, `EBITDA (ytd)`, `Free Cash Flow (ytd budget)`, `Free Cash Flow (ytd)`, `General and Administrative Expense (ytd budget)`, `General and Administrative Expense (ytd)`, `Gross Profit (ytd budget)`, `Gross Profit (ytd)`, `Net New ARR (ytd budget)`, `Net New ARR (ytd)`, `New Business ARR (ytd)`, `Operating Cash Flow (ytd)`, `Operating Expenses (ytd budget)`, `Operating Expenses (ytd)`, `P&L Basis Actual`, `P&L Basis Budget`, `Payroll Expense (ytd budget)`, `Payroll Expense (ytd)`, `Reporting Period`, `Research and Development Expense (ytd budget)`, `Research and Development Expense (ytd)`, `Revenue (ytd budget)`, `Revenue (ytd)`, `Sales and Marketing Expense (ytd budget)`, `Sales and Marketing Expense (ytd)`, `Total Costs (ytd budget)`, `Total Costs (ytd)`

**Labels with new guards (11):** `ARR at forecast horizon vs today label`, `ARR vs last year label`, `Cash Balance at forecast horizon vs today label`, `EBITDA (forecast horizon) vs actual label`, `EBITDA (ytd) vs budget label`, `EBITDA Margin (ytd) vs budget label`, `Gross Margin (ytd) vs budget label`, `Net New ARR (ytd) vs budget label`, `Revenue (forecast horizon) vs actual label`, `Revenue (ytd) vs budget label`, `Total Costs (ytd) vs budget label`

**Changed because they depend on the above (37):** `ARR at forecast horizon vs today color`, `ARR vs last year color`, `Cash Balance at forecast horizon vs today color`, `Cash Conversion (ytd) (%)`, `Cost variance color (ytd)`, `EBITDA (forecast horizon) vs actual color`, `EBITDA (ytd ly)`, `EBITDA (ytd) vs budget color`, `EBITDA Margin (ytd budget) (%)`, `EBITDA Margin (ytd) (%)`, `EBITDA Margin (ytd) vs budget color`, `EBITDA Margin variance to budget (ytd) (pp)`, `EBITDA growth (ytd) (%)`, `EBITDA variance to budget (ytd)`, `EBITDA variance to budget (ytd) (%)`, `Gross Margin (ytd budget) (%)`, `Gross Margin (ytd) (%)`, `Gross Margin (ytd) vs budget color`, `Gross Margin variance to budget (ytd) (pp)`, `Gross Profit (ytd ly)`, `Net New ARR (ytd) vs budget color`, `Operating Expenses variance to budget (ytd)`, `Operating Expenses variance to budget (ytd) (%)`, `P&L Basis Variance`, `P&L YTD Actual`, `P&L YTD Budget`, `P&L YTD Variance`, `Payroll Expense (ytd) share label`, `Revenue (forecast horizon) vs actual color`, `Revenue (ytd ly)`, `Revenue (ytd) vs budget color`, `Revenue growth (ytd) (%)`, `Revenue variance to budget (ytd)`, `Revenue variance to budget (ytd) (%)`, `Total Costs (ytd) vs budget color`, `Total Costs variance to budget (ytd)`, `Total Costs variance to budget (ytd) (%)`

## Label text changes at the seed as-of
| Label | Values changed | First example (context: before -> after) |
|---|---|---|
| `ARR at forecast horizon vs today label` | 5 | sweep sep26: '▼ 100,0% vs Sep 2026' -> 'no forecast' |
| `ARR vs last year label` | 4 | sweep all: '▼ 100,0% vs last year' -> 'no actual yet' |
| `Cash Balance at forecast horizon vs today label` | 5 | sweep sep26: '▼ 100,0% vs Sep 2026' -> 'no forecast' |
| `EBITDA (forecast horizon) vs actual label` | 5 | sweep sep26: '▼ 100,0% vs last 12 months' -> 'no forecast' |
| `EBITDA (ytd) vs budget label` | 8 | sweep all: 'no budget' -> 'no actual yet' |
| `EBITDA Margin (ytd) vs budget label` | 8 | sweep all: 'no budget' -> 'no actual yet' |
| `Gross Margin (ytd) vs budget label` | 6 | sweep all: 'no budget' -> 'no actual yet' |
| `Net New ARR (ytd) vs budget label` | 8 | sweep all: 'no budget' -> 'no actual yet' |
| `Revenue (forecast horizon) vs actual label` | 5 | sweep sep26: '▼ 100,0% vs last 12 months' -> 'no forecast' |
| `Revenue (ytd) vs budget label` | 6 | sweep all: 'no budget' -> 'no actual yet' |
| `Total Costs (ytd) vs budget label` | 8 | sweep all: 'no budget' -> 'no actual yet' |

(The "before" text of the legacy baseline uses the Polish decimal comma; the colour measures follow their label.)

## Not changed on purpose
Quarter-to-date and month-to-date measures; every non-YTD measure; the budget caps of milestone 2.1 (they sit inside the budget lookup and still apply on top of the fiscal window).

## Update (2.2 review): `(ytd ly)` and growth only cover months with an actual
`Revenue (ytd ly)`, `EBITDA (ytd ly)`, `Gross Profit (ytd ly)` and the P&L prior-year basis now cut the current dates to the months that have an actual before they are shifted one year back (`KEEPFILTERS('Date'[Period Type] = "Actual")`, the same pattern as the budget cap of 2.1). The growth measures (revenue, EBITDA, gross profit, ARR growth and the two YTD growth measures) are blank for a period without an actual instead of -100%. Everything else is unchanged; the regression lists the changes (`tests/outlook_changes.md`).
