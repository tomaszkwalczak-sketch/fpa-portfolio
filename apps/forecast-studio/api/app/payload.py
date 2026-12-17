"""The publish payload of one scenario (FORECAST_STUDIO.md section 4.9), the input of plan.usp_PublishVersion.

Pure: engine results in, a plain dict out. Everything is rounded to cents here, in a way that keeps the identities the procedure
checks (the ARR bridge closes, cash rolls forward) exact:
  * subscription and usage revenue are split by region and product as the forecast itself splits subscription revenue (an adjustment
    on them follows the same split); every other account has no region or product and the procedure allocates it by the usual mix;
  * in the ARR bridge the price uplift is part of expansion, and any rounding cent goes to expansion or churn;
  * headcount is rounded by largest remainder, so the departments add up to the rounded total;
  * cash: closing and opening are the engine's; free cash flow includes interest income (the definition of demo.CashFlow and of
    Power BI) and the change in working capital is what is left between EBITDA and operating cash flow.
`totals` are the engine's own figures; the procedure compares what it stored with them and refuses a difference above EUR 1.
"""

from __future__ import annotations

import math

from engine import ENGINE_VERSION
from engine.calculate import ScenarioResult
from engine.state import HistoryState, N

from . import baseline
from .history import Actuals

# Subscription and usage revenue are published by region and product; both follow the subscription split.
SPLIT_ACCOUNTS = 2  # the first two revenue accounts of the dimensions


class PayloadError(ValueError):
    """The forecast cannot be published as it is; the message says why."""


def _cents(value: float) -> int:
    return int(round(value * 100))


def _eur(values: list[int]) -> list[float]:
    return [v / 100 for v in values]


def _largest_remainder(total: int, weights: list[float]) -> list[int]:
    """Whole parts of `total` in proportion to `weights`, adding up to `total` exactly."""
    whole = sum(weights)
    if whole <= 0:
        return [0] * len(weights)
    raw = [total * w / whole for w in weights]
    parts = [math.floor(r) for r in raw]
    for i in sorted(range(len(raw)), key=lambda k: (parts[k] - raw[k], k))[: total - sum(parts)]:
        parts[i] += 1
    return parts


def _pnl_rows(history: HistoryState, result: ScenarioResult) -> list[dict]:
    dims = history.dims
    sub = result.operating.sub_cells
    cells = [(r, j) for r in range(len(dims.regions)) for j in range(len(dims.products))]
    has_split = all(sum(sub[r][j][m] for r, j in cells) > 0 for m in range(N))
    split_codes = set(dims.revenue_accounts[:SPLIT_ACCOUNTS]) if has_split else set()
    rows: list[dict] = []
    for account in dims.accounts:
        amounts = [_cents(v) for v in result.pl[account.code]]
        if any(v < 0 for v in amounts):
            month = history.months[next(m for m, v in enumerate(amounts) if v < 0)]
            raise PayloadError(f"{account.name} is below zero in {month:%b %Y}.")
        if account.code not in split_codes:
            rows.append({"accountCode": account.code, "region": None, "product": None, "department": None, "amounts": _eur(amounts)})
            continue
        by_month = [_largest_remainder(amounts[m], [sub[r][j][m] for r, j in cells]) for m in range(N)]
        for i, (r, j) in enumerate(cells):
            rows.append(
                {
                    "accountCode": account.code,
                    "region": dims.regions[r],
                    "product": dims.products[j],
                    "department": None,
                    "amounts": _eur([by_month[m][i] for m in range(N)]),
                }
            )
    return rows


def _arr_rows(history: HistoryState, result: ScenarioResult) -> list[dict]:
    rows = []
    for r, region in enumerate(history.dims.regions):
        for j, product in enumerate(history.dims.products):
            cell = result.operating.bridge_cells[r][j]
            out = {k: [] for k in ("open", "newBusiness", "expansion", "contraction", "churn", "close")}
            previous = _cents(history.arr[r][j])
            for m in range(N):
                new, con, churn = _cents(cell["nb"][m]), _cents(cell["con"][m]), _cents(cell["churn"][m])
                expansion = _cents(cell["exp"][m] + cell["up"][m])
                close = _cents(cell["close"][m])
                residual = close - (previous + new + expansion - con - churn)  # a rounding cent or two
                if residual > 0:
                    expansion += residual
                else:
                    churn -= residual
                for key, value in zip(out, (previous, new, expansion, con, churn, close), strict=True):
                    out[key].append(value)
                previous = close
            rows.append({"region": region, "product": product, **{k: _eur(v) for k, v in out.items()}})
    return rows


def _headcount_rows(history: HistoryState, result: ScenarioResult) -> list[dict]:
    departments = history.dims.departments
    by_month = [
        _largest_remainder(math.floor(result.operating.hc_total[m] + 0.5), [d.close[m] for d in result.operating.dept]) for m in range(N)
    ]
    return [{"department": d.name, "close": [by_month[m][i] for m in range(N)]} for i, d in enumerate(departments)]


def _cash_series(result: ScenarioResult) -> dict[str, list[float]]:
    cash = result.cash
    keys = ("opening", "ebitda", "cashTaxes", "interest", "workingCapital", "operatingCashFlow", "capex", "freeCashFlow", "closing")
    out: dict[str, list[int]] = {k: [] for k in keys}
    opening = _cents(cash.open[0])
    for m in range(N):
        closing = _cents(cash.close[m])
        ebitda, taxes, interest = _cents(result.ebitda[m]), -_cents(cash.tax[m]), _cents(cash.interest[m])
        capex = _cents(cash.capex[m])
        free = closing - opening
        operating = free + capex
        values = (opening, ebitda, taxes, interest, operating - ebitda - taxes - interest, operating, capex, free, closing)
        for key, value in zip(keys, values, strict=True):
            out[key].append(value)
        opening = closing
    return {k: _eur(v) for k, v in out.items()}


def _metrics(revenue: list[float], ebitda: list[float], arr: list[float]) -> dict[str, list[float]]:
    return {name: _eur([_cents(v) for v in values]) for name, values in (("Revenue", revenue), ("EBITDA", ebitda), ("ARR", arr))}


def naive_step(actuals: Actuals) -> dict[str, list[float]]:
    """The last actual month repeated: revenue, EBITDA and closing ARR (section 4.9)."""
    revenue = sum(actuals.pl[c][N - 1] for c in actuals.dims.revenue_accounts)
    arr = sum(sum(row) for row in actuals.arr_close)
    return _metrics([revenue] * N, [actuals.ebitda_history[N - 1]] * N, [arr] * N)


def statistical_step(actuals: Actuals, run: baseline.ModelRunData, choices: dict[str, str] | None = None) -> dict[str, list[float]]:
    """The statistical baseline. It has series for revenue and non-payroll accounts only, so payroll repeats the last actual month,
    and ARR is the statistical subscription revenue of the month x 12 (an approximation)."""
    totals: dict[str, list[float]] = {}
    for account in actuals.dims.accounts:
        keys = [] if account.kind == "pay" else baseline.account_series(run, account.code)
        if keys:
            rows = [run.chosen(k, choices) for k in keys]
            totals[account.code] = [sum(r.forecast[m] for r in rows) for m in range(N)]
        else:
            totals[account.code] = [actuals.pl[account.code][N - 1]] * N
    codes = actuals.dims.revenue_accounts
    revenue = [sum(totals[c][m] for c in codes) for m in range(N)]
    costs = [sum(v[m] for c, v in totals.items() if c not in codes) for m in range(N)]
    return _metrics(revenue, [revenue[m] - costs[m] for m in range(N)], [totals[codes[0]][m] * 12 for m in range(N)])


def build(
    actuals: Actuals,
    history: HistoryState,
    run: baseline.ModelRunData | None,
    final: ScenarioResult,
    drivers_only: ScenarioResult,
    *,
    version_id: int,
    forecast_case: str,
    choices: dict[str, str] | None = None,
    totals: dict[str, float] | None = None,
) -> dict:
    """`final` is the scenario to publish, `drivers_only` the same drivers without adjustments. Without a baseline run the
    Statistical step is left out. `totals` are the figures the visitor saw; by default the engine's own."""
    steps = {"Naive": naive_step(actuals)}
    if run is not None:
        steps["Statistical"] = statistical_step(actuals, run, choices)
    for name, result in (("DriversOnly", drivers_only), ("Final", final)):
        steps[name] = _metrics(result.revenue, result.ebitda, result.operating.bridge["close"])
    return {
        "versionId": version_id,
        "asOf": history.as_of.isoformat(),
        "engineVersion": ENGINE_VERSION,
        "forecastCase": forecast_case,
        "months": [d.isoformat() for d in history.months],
        "pnl": _pnl_rows(history, final),
        "arr": _arr_rows(history, final),
        "headcount": _headcount_rows(history, final),
        "cash": _cash_series(final),
        "steps": steps,
        "totals": totals
        or {
            "revenue": sum(final.revenue),
            "ebitda": sum(final.ebitda),
            "closingArr": final.operating.bridge["close"][N - 1],
            "closingCash": final.cash.close[N - 1],
        },
    }
