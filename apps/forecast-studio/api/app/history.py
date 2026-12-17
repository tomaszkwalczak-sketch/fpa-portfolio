"""Reads the database into the engine's inputs (FORECAST_STUDIO.md sections 3 and 4.1).

Nothing here names a month: the as-of month is demo.SyntheticDataNotice.ActualsThrough, the 12 forecast months are the next
12 month-ends of demo.Date, and the 12 actual months are the 12 month-ends up to the as-of month. The reading (`load_actuals`) is
separate from the building (`build_history`, `engine_settings`) so the building can be tested without a database.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from engine.state import (
    Account,
    CovenantSettings,
    Department,
    Dimensions,
    EngineSettings,
    HistoryState,
    OpenDeal,
)

N = 12
FUNCTION_CODE = {
    "Cost of Goods Sold": "COGS",
    "Sales & Marketing": "S&M",
    "Research & Development": "R&D",
    "General & Administrative": "G&A",
}
RD_DEPARTMENT = "Research & Development"
PS_DEPARTMENT = "Professional Services"
NA_REGION = "North America"
CAPEX_CATEGORIES = ("Maintenance", "New-hire equipment", "Projects")


def key(d: date) -> int:
    return d.year * 10000 + d.month * 100 + d.day


@dataclass
class Actuals:
    """Everything read from the database, as plain numbers. Series are aligned with `hist_months` (12 actual months, oldest
    first) so that position m is the same calendar month as forecast month m, one year earlier."""

    as_of: date
    forecast_months: list[date]
    hist_months: list[date]
    dims: Dimensions
    pl: dict[str, list[float]]  # account code -> 12 monthly actuals
    ebitda_history: list[float]
    nb: list[list[float]]  # [region][month] new-business ARR
    exp: list[list[float]]
    con: list[list[float]]
    churn: list[list[float]]
    open_arr: list[list[float]]  # [region][month] opening ARR, all products
    nb_by_product: list[float]  # 12-month total per product
    arr_close: list[list[float]]  # [region][product] closing ARR in the as-of month
    hc_close: list[float]  # per department, as-of month
    hc_series: list[list[float]]  # [dept][13]: the month before the first actual month, then the 12 actual months
    budget_hc: list[list[float | None]]  # [dept][13]: the as-of month, then the 12 forecast months (None where no budget exists)
    cash: float
    deferred: float
    bills: dict[str, list[float]]
    costs_last2: dict[str, list[float]]
    capex: dict[str, list[float]]  # category -> 12 monthly actuals
    pipe_created: list[list[float]]  # [region][24]: up to 24 actual months ending at the as-of month, oldest first
    pipe_won: list[list[float]]
    pipe_cycle: list[float]  # average sales cycle in months, per region
    open_deals: list[OpenDeal]
    fx_ref: float
    settings: dict[str, str] = field(default_factory=dict)


# ----------------------------------------------------------------------------- reading


def _rows(conn, sql: str, *params: Any) -> list[tuple]:
    return [tuple(r) for r in conn.cursor().execute(sql, *params).fetchall()]


def _f(v: Any) -> float:
    return float(v) if v is not None else 0.0


def load_actuals(conn) -> Actuals:  # noqa: PLR0915  (one straight reading of the tables; splitting it would hide the order)
    as_of_row = _rows(conn, "SELECT ActualsThrough FROM [demo].[SyntheticDataNotice]")
    if len(as_of_row) != 1:
        raise RuntimeError("demo.SyntheticDataNotice must hold exactly one row.")
    as_of: date = as_of_row[0][0]
    forecast = [
        r[0] for r in _rows(conn, "SELECT TOP (12) [Date] FROM [demo].[Date] WHERE IsMonthEnd = 1 AND [Date] > ? ORDER BY [Date]", as_of)
    ]
    past = [
        r[0]
        for r in _rows(conn, "SELECT TOP (25) [Date] FROM [demo].[Date] WHERE IsMonthEnd = 1 AND [Date] <= ? ORDER BY [Date] DESC", as_of)
    ][::-1]
    if len(forecast) < N or len(past) < N + 1:
        raise RuntimeError("demo.Date must hold 12 month-ends after the as-of month and 13 up to it.")
    hist = past[-N:]
    prior = past[-N - 1]
    first_key, as_of_key = key(hist[0]), key(as_of)
    hist_index = {key(d): i for i, d in enumerate(hist)}

    # ---- dimensions
    region_rows = _rows(conn, "SELECT RegionKey, Region FROM [demo].[Region] ORDER BY SortOrder, RegionKey")
    product_rows = _rows(conn, "SELECT ProductKey, Product FROM [demo].[Product] ORDER BY SortOrder, ProductKey")
    dept_rows = _rows(
        conn,
        "SELECT d.DepartmentKey, d.Department, d.CostFunction FROM [demo].[Department] d "
        "WHERE d.DepartmentKey IN (SELECT DepartmentKey FROM [demo].[Headcount] WHERE ScenarioKey = 1) "
        "ORDER BY d.SortOrder, d.DepartmentKey",
    )
    account_rows = _rows(
        conn, "SELECT AccountCode, Account, AccountGroup, CostType, DepartmentKey, IsRevenue FROM [demo].[Account] ORDER BY AccountCode"
    )
    accounts: list[Account] = []
    payroll_of: dict[int, str] = {}
    for code, name, group, cost_type, dept_key, is_rev in account_rows:
        if is_rev:
            accounts.append(Account(code, name, "rev", None))
            continue
        kind = "pay" if cost_type == "Payroll" else "np"
        accounts.append(Account(code, name, kind, FUNCTION_CODE[group]))
        if kind == "pay" and "commission" not in name.lower():
            payroll_of[dept_key] = code
    departments = []
    for dept_key, name, function in dept_rows:
        if dept_key not in payroll_of:
            raise RuntimeError(f"department {name} has headcount but no payroll account")
        role = "rd" if name == RD_DEPARTMENT else "ps" if name == PS_DEPARTMENT else None
        departments.append(Department(str(dept_key), name, FUNCTION_CODE[function], payroll_of[dept_key], role))
    regions = [r[1] for r in region_rows]
    dims = Dimensions(
        regions=tuple(regions),
        products=tuple(r[1] for r in product_rows),
        departments=tuple(departments),
        accounts=tuple(accounts),
        na_region=regions.index(NA_REGION) if NA_REGION in regions else None,
    )
    region_ix = {r[0]: i for i, r in enumerate(region_rows)}
    product_ix = {r[0]: i for i, r in enumerate(product_rows)}
    dept_ix = {int(d.key): i for i, d in enumerate(departments)}

    # ---- profit and loss, actual scenario (key 1), the 12 actual months
    pl = {a.code: [0.0] * N for a in accounts}
    for date_key, code, amount in _rows(
        conn,
        "SELECT f.DateKey, a.AccountCode, SUM(f.Amount) FROM [demo].[Financials] f JOIN [demo].[Account] a ON a.AccountKey = f.AccountKey "
        "WHERE f.ScenarioKey = 1 AND f.DateKey BETWEEN ? AND ? GROUP BY f.DateKey, a.AccountCode",
        first_key,
        as_of_key,
    ):
        if date_key in hist_index:
            pl[code][hist_index[date_key]] = _f(amount)
    revenue_codes = {a.code for a in accounts if a.kind == "rev"}
    ebitda = [sum(pl[c][m] for c in revenue_codes) - sum(pl[a.code][m] for a in accounts if a.kind != "rev") for m in range(N)]

    # ---- ARR bridge, actual scenario
    shape = (len(regions), N)
    nb, exp, con, churn, open_arr = ([[0.0] * N for _ in range(shape[0])] for _ in range(5))
    nb_by_product = [0.0] * len(product_rows)
    arr_close = [[0.0] * len(product_rows) for _ in regions]
    for date_key, rk, pk, o, n_, e, c, ch, cl in _rows(
        conn,
        "SELECT DateKey, RegionKey, ProductKey, SUM(OpeningARR), SUM(NewBusinessARR), SUM(ExpansionARR), "
        "SUM(ContractionARR), SUM(ChurnedARR), SUM(ClosingARR) "
        "FROM [demo].[RecurringRevenue] WHERE ScenarioKey = 1 AND DateKey BETWEEN ? AND ? GROUP BY DateKey, RegionKey, ProductKey",
        first_key,
        as_of_key,
    ):
        m, r, p = hist_index[date_key], region_ix[rk], product_ix[pk]
        open_arr[r][m] += _f(o)
        nb[r][m] += _f(n_)
        exp[r][m] += _f(e)
        con[r][m] += _f(c)
        churn[r][m] += _f(ch)
        nb_by_product[p] += _f(n_)
        if date_key == as_of_key:
            arr_close[r][p] += _f(cl)

    # ---- headcount (actual, 13 months) and the budget path (as-of month and the 12 forecast months)
    hc_series = [[0.0] * (N + 1) for _ in departments]
    month_pos = {key(d): i for i, d in enumerate([prior, *hist])}
    for date_key, dk, count in _rows(
        conn,
        "SELECT DateKey, DepartmentKey, Headcount FROM [demo].[Headcount] WHERE ScenarioKey = 1 AND DateKey BETWEEN ? AND ?",
        key(prior),
        as_of_key,
    ):
        if dk in dept_ix and date_key in month_pos:
            hc_series[dept_ix[dk]][month_pos[date_key]] = _f(count)
    budget_pos = {key(d): i for i, d in enumerate([as_of, *forecast])}
    budget_hc: list[list[float | None]] = [[None] * (N + 1) for _ in departments]
    for date_key, dk, count in _rows(
        conn,
        "SELECT DateKey, DepartmentKey, Headcount FROM [demo].[Headcount] WHERE ScenarioKey = 2 AND DateKey BETWEEN ? AND ?",
        as_of_key,
        key(forecast[-1]),
    ):
        if dk in dept_ix and date_key in budget_pos:
            budget_hc[dept_ix[dk]][budget_pos[date_key]] = _f(count)

    # ---- cash, deferred revenue and the last two months' billings by stream
    cash_rows = _rows(conn, "SELECT ClosingCash FROM [demo].[CashFlow] WHERE ScenarioKey = 1 AND DateKey = ?", as_of_key)
    wc_rows = _rows(
        conn,
        "SELECT DateKey, DeferredRevenue, OpeningDeferredRevenue FROM [demo].[WorkingCapital] WHERE ScenarioKey = 1 AND DateKey IN (?, ?)",
        key(hist[-1]),
        key(hist[-2]),
    )
    if not cash_rows or len(wc_rows) != 2:
        raise RuntimeError("the as-of month has no cash flow or working-capital row")
    wc = {r[0]: (_f(r[1]), _f(r[2])) for r in wc_rows}
    sub_code, usage_code, ps_code = "4010", "4020", "4030"
    bills: dict[str, list[float]] = {"s": [], "u": [], "p": []}
    for i in (N - 2, N - 1):
        closing, opening = wc[key(hist[i])]
        bills["s"].append(pl[sub_code][i] + closing - opening)
        bills["u"].append(pl[usage_code][i])
        bills["p"].append(pl[ps_code][i])
    costs_last2 = {
        fn: [sum(pl[a.code][i] for a in accounts if a.kind == "np" and a.function == fn) for i in (N - 2, N - 1)] for fn in dims.functions
    }

    # ---- capex, pipeline, open deals, FX
    capex = {c: [0.0] * N for c in CAPEX_CATEGORIES}
    for date_key, category, amount in _rows(
        conn,
        "SELECT DateKey, CapexCategory, Amount FROM [demo].[Capex] WHERE ScenarioKey = 1 AND DateKey BETWEEN ? AND ?",
        first_key,
        as_of_key,
    ):
        if category in capex and date_key in hist_index:
            capex[category][hist_index[date_key]] += _f(amount)
    pipe_rows = _rows(
        conn,
        "SELECT TOP (24) [Date] FROM [demo].[Date] WHERE IsMonthEnd = 1 AND [Date] <= ? ORDER BY [Date] DESC",
        as_of,
    )
    pipe_months = [r[0] for r in pipe_rows][::-1]
    pipe_pos = {key(d): i for i, d in enumerate(pipe_months)}
    pipe_created = [[0.0] * 24 for _ in regions]
    pipe_won = [[0.0] * 24 for _ in regions]
    cycle_sum = [0.0] * len(regions)
    cycle_n = [0] * len(regions)
    offset = 24 - len(pipe_months)  # right-align when less than 24 months exist
    for date_key, rk, created, won, cycle in _rows(
        conn,
        "SELECT DateKey, RegionKey, PipelineCreatedARR, WonARR, AvgSalesCycleMonths FROM [demo].[Pipeline] WHERE DateKey BETWEEN ? AND ?",
        key(pipe_months[0]),
        as_of_key,
    ):
        if date_key in pipe_pos and rk in region_ix:
            r, i = region_ix[rk], pipe_pos[date_key] + offset
            pipe_created[r][i] = _f(created)
            pipe_won[r][i] = _f(won)
            if date_key in hist_index:
                cycle_sum[r] += _f(cycle)
                cycle_n[r] += 1
    forecast_pos = {(d.year, d.month): i for i, d in enumerate(forecast)}
    deals: list[OpenDeal] = []
    for name, rk, pk, close_key, stage, prob, arr in _rows(
        conn,
        "SELECT DealName, RegionKey, ProductKey, ExpectedCloseDateKey, Stage, Probability, ARR FROM [demo].[PipelineDeal] "
        "WHERE ExpectedCloseDateKey > ? ORDER BY DealKey",
        as_of_key,
    ):
        month = forecast_pos.get((close_key // 10000, close_key // 100 % 100))
        if month is not None and rk in region_ix and pk in product_ix:
            deals.append(OpenDeal(name, region_ix[rk], product_ix[pk], month, _f(arr), _f(prob), stage))
    fx_rows = _rows(conn, "SELECT RateToEur FROM [demo].[FxRate] WHERE DateKey = ? AND Currency = 'USD'", as_of_key)
    if not fx_rows:
        raise RuntimeError("the as-of month has no USD rate")

    settings = {k: v for k, v in _rows(conn, "SELECT SettingKey, SettingValue FROM [plan].[Setting]")}

    return Actuals(
        as_of=as_of,
        forecast_months=forecast,
        hist_months=hist,
        dims=dims,
        pl=pl,
        ebitda_history=ebitda,
        nb=nb,
        exp=exp,
        con=con,
        churn=churn,
        open_arr=open_arr,
        nb_by_product=nb_by_product,
        arr_close=arr_close,
        hc_close=[row[N] for row in hc_series],
        hc_series=hc_series,
        budget_hc=budget_hc,
        cash=_f(cash_rows[0][0]),
        deferred=wc[key(hist[-1])][0],
        bills=bills,
        costs_last2=costs_last2,
        capex=capex,
        pipe_created=pipe_created,
        pipe_won=pipe_won,
        pipe_cycle=[cycle_sum[r] / cycle_n[r] if cycle_n[r] else 0.0 for r in range(len(regions))],
        open_deals=deals,
        fx_ref=_f(fx_rows[0][0]),
        settings=settings,
    )


# ----------------------------------------------------------------------------- building (no database)


def build_history(a: Actuals) -> HistoryState:
    return HistoryState(
        as_of=a.as_of,
        months=tuple(a.forecast_months),
        dims=a.dims,
        arr=a.arr_close,
        hc=a.hc_close,
        cash=a.cash,
        deferred=a.deferred,
        bills=a.bills,
        costs=a.costs_last2,
        ebitda_history=a.ebitda_history,
        fx_ref=a.fx_ref,
        open_deals=tuple(a.open_deals),
    )


def setting_float(settings: dict[str, str], name: str) -> float:
    if name not in settings:
        raise RuntimeError(f"plan.Setting has no row {name}")
    return float(settings[name])


def collection_split(s: dict[str, str]) -> tuple[float, float]:
    """The share of billings collected one and two months later. It follows the measured days (receivables / billings x 30): receivables
    hold the whole month's billings plus the share of the month before that is still unpaid, so days = 30 x (1 + second share). The stored
    Collection.* shares are used only when the measured days are missing."""
    if "WorkingCapital.DsoDays" in s:
        second = min(1.0, max(0.0, float(s["WorkingCapital.DsoDays"]) / 30 - 1))
        return 1 - second, second
    return setting_float(s, "Collection.Month1Pct") / 100, setting_float(s, "Collection.Month2Pct") / 100


def engine_settings(a: Actuals) -> EngineSettings:
    """The cash and covenant parameters of plan.Setting (derived from demo.WorkingCapital by the roll-forward job)."""
    s = a.settings
    deferred_index = json.loads(s["WorkingCapital.DeferredIndex"])  # by calendar month, January first, already includes the "half of ARR"
    if len(deferred_index) != 12:
        raise RuntimeError("WorkingCapital.DeferredIndex needs 12 values")
    schedule: dict[date, float] = {}
    prefix = "Covenant.MinLtmEbitda."
    for k, v in s.items():
        if k.startswith(prefix) and k != prefix + "FlatAfter":
            schedule[date.fromisoformat(k[len(prefix) :])] = float(v)
    covenants = CovenantSettings(
        min_ltm_ebitda=schedule,
        flat_after=float(s[prefix + "FlatAfter"]) if prefix + "FlatAfter" in s else None,
        min_liquidity=setting_float(s, "Covenant.MinLiquidity"),
        max_net_leverage=setting_float(s, "Covenant.MaxNetLeverage"),
        revolver=setting_float(s, "Covenant.RevolverFacility"),
    )
    # deferred revenue = UpfrontShare x (half of closing ARR) x index of the calendar month (see database/seed/load_settings.py)
    return EngineSettings(
        upf=setting_float(s, "WorkingCapital.UpfrontShare") * 0.5,
        def_idx=[float(deferred_index[d.month - 1]) for d in a.forecast_months],
        collect=collection_split(s),
        pay=(setting_float(s, "Payment.Month1Pct") / 100, setting_float(s, "Payment.Month2Pct") / 100),
        tax_pct=setting_float(s, "Tax.Pct") / 100,
        interest_pct=setting_float(s, "Interest.Pct") / 100,
        covenants=covenants,
    )
