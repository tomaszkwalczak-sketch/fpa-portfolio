"""Default drivers derived from the last 12 actual months (FORECAST_STUDIO.md section 4.1).

A pure function of `Actuals` (app/history.py): no database, no month names. Position m of every 12-value series is forecast
month m, and the same calendar month one year earlier is actual month m, so "the prior-year pattern" is simply the actuals in
order.
"""

from __future__ import annotations

import math

from engine.drivers import (
    Capex,
    CostAccount,
    Costs,
    DeptDrivers,
    Drivers,
    Fx,
    People,
    Pipe,
    RegionDrivers,
)

from .history import Actuals, setting_float

N = 12

# Starting method of each non-payroll account (the table in section 4.1). An account that is not listed starts as a fixed amount.
COST_METHOD = {
    "5010": "pctRev",  # hosting: percent of subscription and usage revenue
    "5030": "pctRev",
    "6040": "pctRev",
    "6050": "perHead",
    "6120": "perHead",  # R&D heads only
    "6220": "fixed",
    "6230": "perHead",
    "6240": "perHead",
}


def _safe_div(a: float, b: float, default: float = 0.0) -> float:
    return a / b if b else default


def _pattern(values: list[float], bases: list[float]) -> tuple[float, list[float]]:
    """(overall ratio, monthly pattern around it): the pattern is each month's ratio divided by the overall ratio."""
    ratio = _safe_div(sum(values), sum(bases))
    return ratio, [(_safe_div(v, b) / ratio if ratio and b else 1.0) for v, b in zip(values, bases, strict=True)]


METHODS = ("pctRev", "perHead", "fixed")


def _averages(a: Actuals) -> tuple[list[list[float]], list[float], list[float], list[float]]:
    """Average headcount per department and month, (previous month-end + this month-end) / 2, and its totals: all, R&D, services."""
    dept_avg = [[(row[m] + row[m + 1]) / 2 for m in range(N)] for row in a.hc_series]
    total = [sum(d[m] for d in dept_avg) for m in range(N)]
    rd = [sum(dept_avg[i][m] for i, d in enumerate(a.dims.departments) if d.role == "rd") for m in range(N)]
    ps = [sum(dept_avg[i][m] for i, d in enumerate(a.dims.departments) if d.role == "ps") for m in range(N)]
    return dept_avg, total, rd, ps


def cost_history(a: Actuals) -> dict[str, dict[str, tuple[float, list[float]]]]:
    """For every non-payroll account and every method: (value, seasonality) that describe the last 12 actual months.

    The default drivers use the account's starting method; the other two are what the Costs tab fills in when the method changes.
    """
    rev_codes = a.dims.revenue_accounts
    revenue = [sum(a.pl[c][m] for c in rev_codes) for m in range(N)]
    sub_usage = [a.pl[rev_codes[0]][m] + a.pl[rev_codes[1]][m] for m in range(N)]
    _, total_avg, rd_avg, _ = _averages(a)
    out: dict[str, dict[str, tuple[float, list[float]]]] = {}
    for acc in a.dims.accounts:
        if acc.kind != "np":
            continue
        series = a.pl[acc.code]
        ratio, share = _pattern(series, sub_usage if acc.code == a.dims.hosting_account else revenue)
        per_head, heads = _pattern(series, rd_avg if acc.function == "R&D" else total_avg)
        _, month = _pattern(series, [1.0] * N)
        out[acc.code] = {"pctRev": (ratio * 100, share), "perHead": (per_head, heads), "fixed": (sum(series) / N, month)}
    return out


def default_drivers(a: Actuals) -> Drivers:
    dims = a.dims
    s = a.settings
    attr = setting_float(s, "AttritionPct")
    merit = setting_float(s, "MeritPct")
    pl = a.pl

    rev_codes = dims.revenue_accounts
    revenue = [sum(pl[c][m] for c in rev_codes) for m in range(N)]
    dept_avg, _, _, ps_avg = _averages(a)

    # ---- revenue, per region
    nb_company = [sum(a.nb[r][m] for r in range(len(dims.regions))) for m in range(N)]
    nb_mean = sum(nb_company) / N
    seas_nb = [_safe_div(v, nb_mean, 1.0) for v in nb_company]
    regions: list[RegionDrivers] = []
    for r in range(len(dims.regions)):
        nb = sum(a.nb[r]) / N
        avg_open = sum(a.open_arr[r]) / N
        cycle = max(0, min(12, round(a.pipe_cycle[r])))
        created_12 = a.pipe_created[r][12:]
        # win rate: ARR won in the last 12 months over the pipeline created `cycle` months before each of them
        lagged = sum(a.pipe_created[r][12 + t - cycle] for t in range(N))
        win = min(100.0, _safe_div(sum(a.pipe_won[r][12:]), lagged) * 100)
        regions.append(
            RegionDrivers(
                method="runrate",
                nb=nb,
                monthly=[round(nb * seas_nb[m] / 1000) * 1000.0 for m in range(N)],
                pipe=Pipe(created=[sum(created_12) / N] * N, win=win, cycle=cycle),
                expA=_safe_div(sum(a.exp[r]), avg_open) * 100,
                contrA=_safe_div(sum(a.con[r]), avg_open) * 100,
                churnA=_safe_div(sum(a.churn[r]), avg_open) * 100,
            )
        )
    nb_total = sum(a.nb_by_product)
    prod_mix = [_safe_div(v, nb_total) * 100 if nb_total else 100 / len(a.nb_by_product) for v in a.nb_by_product]

    # ---- people: hires follow the budget headcount path, cost per head is today's rate
    last_jan = max((i for i, d in enumerate(a.hist_months) if d.month == 1), default=0)
    depts: list[DeptDrivers] = []
    for i, dept in enumerate(dims.departments):
        path = a.budget_hc[i]
        prev = path[0] if path[0] is not None else a.hc_close[i]
        hires = []
        need = placed = 0.0  # people needed so far, and people already hired: whole people each month, no fraction lost
        for m in range(N):
            nxt = path[m + 1] if path[m + 1] is not None else prev  # no budget for this month: hold the headcount
            need += max(0.0, nxt - prev + prev * attr / 1200)
            step = float(math.floor(need - placed + 0.5))  # rounded half up, against the running total
            hires.append(step)
            placed += step
            prev = nxt
        # payroll per head at the current salary level: months before the last January get the merit step added
        payroll = sum(pl[dept.payroll_account][m] * (1 + merit / 100 if m < last_jan else 1.0) for m in range(N))
        depts.append(DeptDrivers(hires=hires, attrA=attr, cph=_safe_div(payroll, sum(dept_avg[i]))))
    commission_account = dims.commission_account
    commission = _safe_div(sum(pl[commission_account]), sum(nb_company) + sum(sum(row) for row in a.exp)) * 100

    # ---- non-payroll costs
    cost_accounts: dict[str, CostAccount] = {}
    for code, by_method in cost_history(a).items():
        method = COST_METHOD.get(code, "fixed")
        val, pattern = by_method[method]
        cost_accounts[code] = CostAccount(method=method, val=val, seas=pattern[:], py=pattern[:])

    # ---- services billing, usage, capex
    ps_code = rev_codes[2]
    ps_rate = _safe_div(sum(pl[ps_code]), sum(ps_avg))
    _, util = _pattern(pl[ps_code], ps_avg)
    est_hires = 0.0
    for row in a.hc_series:
        for m in range(N):
            est_hires += max(0.0, row[m + 1] - row[m] + row[m] * attr / 1200)
    capex = Capex(
        pct=_safe_div(sum(a.capex["Maintenance"]), sum(revenue)) * 100,
        perHire=_safe_div(sum(a.capex["New-hire equipment"]), est_hires),
    )

    return Drivers(
        regions=regions,
        deals=[],
        seasNB=seas_nb,
        prodMix=prod_mix,
        uplift=setting_float(s, "PriceUpliftPct"),
        usagePct=_safe_div(sum(pl[rev_codes[1]]), sum(pl[rev_codes[0]])) * 100,
        psRate=ps_rate,
        seasUtil=util,
        people=People(depts=depts, merit=merit, commission=commission),
        costs=Costs(acc=cost_accounts),
        capex=capex,
        fx=Fx(start=a.fx_ref, end=a.fx_ref, naUsd=setting_float(s, "Fx.NaUsdPct"), hostUsd=setting_float(s, "Fx.HostUsdPct")),
    )
