"""The calculation engine: drivers -> P&L, ARR bridge, people, capex, FX; adjustments; cash.

A port of the mockup's engine(), applyAdj() and cashCalc() (docs/mockups/forecast-studio-v3.html), proved by the golden
test (tests/test_engine_golden.py), with the three places where FORECAST_STUDIO.md section 4 is more exact than the mockup:
  1. the pipeline method uses the open deals of demo.PipelineDeal until the sales cycle has passed (4.2);
  2. deals the user adds come on top of every method (4.2);
  3. a negative closing ARR or headcount is clamped to zero and flagged (5.3, edge cases).
Everything is a pure function of its arguments. Month index 0 is the month after the as-of month.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .drivers import Adjustment, Drivers
from .state import CashResult, DeptResult, EngineSettings, HistoryState, N, Operating

BRIDGE_KEYS = ("open", "nb", "exp", "up", "con", "churn", "close")

# The price increase reaches the contracts that renew in January, not the whole base: contracts renew all through the year, so about one
# twelfth of the opening ARR does. The history agrees: January expansion is about 0.3% of opening ARR above a normal month, which is a 3%
# increase on one twelfth (milestone 4.10j, engine 1.1.0; before it the increase was applied to all of the ARR).
JANUARY_RENEWAL_SHARE = 1 / 12


def _z() -> list[float]:
    return [0.0] * N


def _bridge() -> dict[str, list[float]]:
    return {k: _z() for k in BRIDGE_KEYS}


def check_shape(h: HistoryState, d: Drivers) -> None:
    """The drivers must fit the dimensions of the database (one entry per region, product and department)."""
    dims = h.dims
    if len(d.regions) != len(dims.regions):
        raise ValueError(f"the drivers need {len(dims.regions)} regions, got {len(d.regions)}")
    if len(d.prodMix) != len(dims.products):
        raise ValueError(f"prodMix needs {len(dims.products)} shares, got {len(d.prodMix)}")
    if len(d.people.depts) != len(dims.departments):
        raise ValueError(f"the people drivers need {len(dims.departments)} departments, got {len(d.people.depts)}")
    np_codes = {a.code for a in dims.accounts if a.kind == "np"}
    unknown = set(d.costs.acc) - np_codes
    if unknown:
        raise ValueError(f"unknown non-payroll account(s): {', '.join(sorted(unknown))}")
    for deal in d.deals:
        if deal.region >= len(dims.regions) or deal.product >= len(dims.products):
            raise ValueError("a named deal points to a region or product that does not exist")


def run_operations(h: HistoryState, d: Drivers) -> Operating:
    check_shape(h, d)
    dims = h.dims
    n_r, n_p, n_d = len(dims.regions), len(dims.products), len(dims.departments)
    jan = h.jan_index
    flags: list[str] = []

    pl = {a.code: _z() for a in dims.accounts}
    by_region = [_bridge() for _ in range(n_r)]
    total = _bridge()
    sub_prod = [_z() for _ in range(n_p)]
    cells = [[_bridge() for _ in range(n_p)] for _ in range(n_r)]  # the bridge and the subscription revenue by region and
    sub_cells = [[_z() for _ in range(n_p)] for _ in range(n_r)]  # product: only the publish payload reads them (section 4.9)
    dept = [DeptResult(_z(), _z(), _z(), _z(), _z(), _z()) for _ in range(n_d)]
    hc_total, hc_avg, hires_total = _z(), _z(), _z()
    capex = {k: _z() for k in ("pct", "hire", "one", "tot")}
    fx = {k: _z() for k in ("rate", "naUsd", "naEur", "revImp", "hostImp")}

    arr = [row[:] for row in h.arr]
    hc = list(h.hc)
    mix_sum = sum(d.prodMix) or 1.0
    merit = d.people.merit / 100

    # open deals (read-only inputs) and the visitor's own deals, as expected ARR by region, product and month
    open_by: dict[tuple[int, int, int], float] = defaultdict(float)
    for od in h.open_deals:
        if 0 <= od.month < N and od.region < n_r and od.product < n_p:
            open_by[(od.region, od.product, od.month)] += od.arr * od.prob
    user_by: dict[tuple[int, int, int], float] = defaultdict(float)
    for ud in d.deals:
        user_by[(ud.region, ud.product, ud.month)] += ud.arr * ud.prob / 100

    rev_codes = dims.revenue_accounts
    for m in range(N):
        rate = d.fx.start + (d.fx.end - d.fx.start) * m / (N - 1)
        fx_factor = h.fx_ref / rate
        usd_share = d.fx.naUsd / 100
        na_factor = (1 - usd_share) + usd_share * fx_factor
        fx["rate"][m] = rate
        sub = sub_const = 0.0

        for r, g in enumerate(d.regions):
            if g.method == "runrate":
                region_new = g.nb * d.seasNB[m]
            elif g.method == "monthly":
                region_new = g.monthly[m]
            else:  # pipeline: open deals until the cycle has passed, then created x win rate, lagged by the cycle
                region_new = g.pipe.created[m - g.pipe.cycle] * g.pipe.win / 100 if m >= g.pipe.cycle else 0.0
            b = by_region[r]
            for j in range(n_p):
                if g.method == "pipeline" and m < g.pipe.cycle:
                    new = open_by[(r, j, m)]
                else:
                    new = region_new * d.prodMix[j] / mix_sum
                new += user_by[(r, j, m)]
                op = arr[r][j]
                exp = op * g.expA / 1200
                con = op * g.contrA / 1200
                churn = op * g.churnA / 1200
                upl = op * d.uplift / 100 * JANUARY_RENEWAL_SHARE if m == jan else 0.0
                close = op + new + exp + upl - con - churn
                if close < 0:  # clamp to zero and keep the bridge closed by taking the shortfall out of churn, then contraction
                    flags.append("arr_clamped")
                    short = -close
                    take = min(short, churn)
                    churn -= take
                    con -= min(short - take, con)
                    close = 0.0
                s = (op + close) / 24
                sub_const += s
                if r == dims.na_region:
                    fx["naUsd"][m] += s * h.fx_ref
                    s *= na_factor
                    fx["naEur"][m] += s
                arr[r][j] = close
                for key, val in (("open", op), ("nb", new), ("exp", exp), ("up", upl), ("con", con), ("churn", churn), ("close", close)):
                    b[key][m] += val
                    cells[r][j][key][m] = val
                sub_cells[r][j][m] = s
                sub_prod[j][m] += s
                sub += s
            for key in BRIDGE_KEYS:
                total[key][m] += b[key][m]
        fx["revImp"][m] = sub - sub_const
        usage = sub * d.usagePct / 100
        usage_const = sub_const * d.usagePct / 100

        avg_total = hires_m = close_total = rd_avg = ps_avg = 0.0
        for i, dp in enumerate(dims.departments):
            p = d.people.depts[i]
            res = dept[i]
            op = hc[i]
            hires = p.hires[m]
            leave = op * p.attrA / 1200
            close = op + hires - leave
            if close < 0:
                flags.append("headcount_clamped")
                leave = op + hires
                close = 0.0
            factor = 1 + merit if (jan is not None and m >= jan) else 1.0
            cph = p.cph * factor
            avg = (op + close) / 2
            pay = avg * cph
            hc[i] = close
            res.open[m], res.hires[m], res.leave[m], res.close[m], res.cph[m], res.pay[m] = op, hires, leave, close, cph, pay
            pl[dp.payroll_account][m] = pay
            avg_total += avg
            hires_m += hires
            close_total += close
            if dp.role == "rd":
                rd_avg = avg
            if dp.role == "ps":
                ps_avg = avg
        hc_total[m], hc_avg[m], hires_total[m] = close_total, avg_total, hires_m

        services = ps_avg * d.psRate * d.seasUtil[m]
        rev = sub + usage + services
        pl[rev_codes[0]][m], pl[rev_codes[1]][m], pl[rev_codes[2]][m] = sub, usage, services
        pl[dims.commission_account][m] = (total["nb"][m] + total["exp"][m]) * d.people.commission / 100

        for code, cost in d.costs.acc.items():
            account = dims.account(code)
            if cost.method == "pctRev":
                base = (sub_const + usage_const) if code == dims.hosting_account else rev
                v = base * cost.val / 100
            elif cost.method == "perHead":
                v = (rd_avg if account.function == "R&D" else avg_total) * cost.val
            else:
                v = cost.val
            v *= cost.seas[m]
            if code == dims.hosting_account:
                host_share = d.fx.hostUsd / 100
                v2 = v * ((1 - host_share) + host_share * fx_factor)
                fx["hostImp"][m] = v2 - v
                v = v2
            for one in d.costs.oneoffs:
                if one.acc == code and one.month == m:
                    v += one.amt
            pl[code][m] = v

        c_pct = rev * d.capex.pct / 100
        c_hire = hires_m * d.capex.perHire
        c_one = sum(o.amt for o in d.capex.oneoffs if o.month == m)
        capex["pct"][m], capex["hire"][m], capex["one"][m], capex["tot"][m] = c_pct, c_hire, c_one, c_pct + c_hire + c_one

    return Operating(
        pl=pl,
        bridge_by_region=by_region,
        bridge=total,
        sub_by_product=sub_prod,
        dept=dept,
        hc_total=hc_total,
        hc_avg=hc_avg,
        hires_total=hires_total,
        capex=capex,
        fx=fx,
        flags=sorted(set(flags)),
        bridge_cells=cells,
        sub_cells=sub_cells,
    )


# ----------------------------------------------------------------------------- adjustments (section 4.5)


@dataclass
class AdjustmentCells:
    """For every (account, month) cell, the adjustments that touched it and by how much (for the P&L cell detail)."""

    cells: dict[tuple[str, int], list[tuple[int, float]]]


def apply_adjustments(pl0: dict[str, list[float]], adjustments: list[Adjustment]) -> tuple[dict[str, list[float]], AdjustmentCells]:
    pl = {code: values[:] for code, values in pl0.items()}
    cells: dict[tuple[str, int], list[tuple[int, float]]] = defaultdict(list)

    for a in adjustments:
        if not a.on or a.acc not in pl0:
            continue
        code, months = a.acc, a.months

        def add(m: int, delta: float, code: str = code, a: Adjustment = a) -> None:
            pl[code][m] += delta
            cells[(code, m)].append((a.id, delta))

        def amount(m: int, code: str = code, a: Adjustment = a, months: list[int] = months) -> float:
            if a.unit == "pct":
                return pl0[code][m] * a.amount / 100
            return a.amount / len(months) if a.spread == "total" else a.amount

        if a.type == "increase":
            for m in months:
                add(m, amount(m))
        elif a.type == "decrease":
            for m in months:
                add(m, -amount(m))
        elif a.type == "replace":
            for m in months:
                add(m, a.amount - pl0[code][m])
        else:  # shift: take the amount out of the source months and put the total into the target month
            moved = 0.0
            for m in months:
                part = amount(m)
                add(m, -part)
                moved += part
            add(a.target, moved)
    return pl, AdjustmentCells(dict(cells))


# ----------------------------------------------------------------------------- cash (section 4.7)


def rev_total(h: HistoryState, pl: dict[str, list[float]]) -> list[float]:
    return [sum(pl[c][m] for c in h.dims.revenue_accounts) for m in range(N)]


def cost_total(h: HistoryState, pl: dict[str, list[float]], function: str | None = None, kind: str | None = None) -> list[float]:
    accounts = [
        a for a in h.dims.accounts if a.kind != "rev" and (function is None or a.function == function) and (kind is None or a.kind == kind)
    ]
    return [sum(pl[a.code][m] for a in accounts) for m in range(N)]


def ebitda(h: HistoryState, pl: dict[str, list[float]]) -> list[float]:
    rev, cost = rev_total(h, pl), cost_total(h, pl)
    return [rev[m] - cost[m] for m in range(N)]


def run_cash(h: HistoryState, pl: dict[str, list[float]], op: Operating, s: EngineSettings) -> CashResult:
    dims = h.dims
    fns = dims.functions
    r = CashResult(
        open=_z(), rc_s=_z(), rc_u=_z(), rc_p=_z(), rc=_z(), pay=_z(), sup={f: _z() for f in fns}, sup_t=_z(),
        tax=_z(), capex=_z(), interest=_z(), net=_z(), close=_z(), fcf=_z(),
    )  # fmt: skip
    cash = h.cash
    deferred = h.deferred
    eb = ebitda(h, pl)
    billed: dict[str, list[float]] = {"s": [], "u": [], "p": []}
    costs: dict[str, list[float]] = {f: [] for f in fns}
    sub_code, usage_code, ps_code = dims.revenue_accounts
    pay_accounts = [a.code for a in dims.accounts if a.kind == "pay"]

    def prev_billed(kind: str, m: int, lag: int) -> float:
        i = m - lag
        return billed[kind][i] if i >= 0 else h.bills[kind][2 + i]

    def prev_cost(fn: str, m: int, lag: int) -> float:
        i = m - lag
        return costs[fn][i] if i >= 0 else h.costs[fn][2 + i]

    for m in range(N):
        r.open[m] = cash
        new_deferred = s.upf * op.bridge["close"][m] * s.def_idx[m]
        billed["s"].append(pl[sub_code][m] + new_deferred - deferred)
        deferred = new_deferred
        billed["u"].append(pl[usage_code][m])
        billed["p"].append(pl[ps_code][m])
        rc = {k: s.collect[0] * prev_billed(k, m, 1) + s.collect[1] * prev_billed(k, m, 2) for k in ("s", "u", "p")}
        r.rc_s[m], r.rc_u[m], r.rc_p[m] = rc["s"], rc["u"], rc["p"]
        r.rc[m] = rc["s"] + rc["u"] + rc["p"]
        r.pay[m] = sum(pl[c][m] for c in pay_accounts)
        for f in fns:
            costs[f].append(sum(pl[a.code][m] for a in dims.accounts if a.kind == "np" and a.function == f))
            r.sup[f][m] = s.pay[0] * prev_cost(f, m, 1) + s.pay[1] * prev_cost(f, m, 2)
            r.sup_t[m] += r.sup[f][m]
        r.tax[m] = max(0.0, eb[m]) * s.tax_pct
        r.capex[m] = op.capex["tot"][m]
        r.interest[m] = cash * s.interest_pct / 12
        r.net[m] = r.rc[m] - r.pay[m] - r.sup_t[m] - r.tax[m] - r.capex[m] + r.interest[m]
        r.fcf[m] = r.net[m] - r.interest[m]
        cash += r.net[m]
        r.close[m] = cash
    return r
