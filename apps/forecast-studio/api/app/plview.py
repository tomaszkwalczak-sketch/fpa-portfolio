"""The P&L table (FORECAST_STUDIO.md section 5.7), built once for the screen and for the Excel export.

The screen and the workbook read the same `PlTable`, so their values cannot differ. Row structure follows the accounts of the
database (function and cost type come from `demo.Account`), nothing about months or accounts is typed here except the three
revenue streams, which the engine itself names (`Dimensions.revenue_accounts`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from engine.calculate import ScenarioResult
from engine.drivers import Drivers
from engine.state import Dimensions

from .attention import month_label

FUNCTION_NAMES = {
    "COGS": "Cost of goods sold",
    "S&M": "Sales and marketing",
    "R&D": "Research and development",
    "G&A": "General and administrative",
}
N = 12


@dataclass(frozen=True)
class FiscalGroup:
    """One fiscal quarter of the 24-month timeline (12 actual months, then 12 forecast months). Fiscal year Oct to Sep, named after the
    year it ends in (Oct-26 to Sep-27 is FY27); Q1 is Oct to Dec, as in `rpt.Date` (DATA_CONTRACT.md).

    The grouping runs ACROSS the actual/forecast boundary: a quarter that holds both actual and forecast months is one group (`FY27 Q1
    (2A + 1F)`). A group with fewer than 3 months (only at the two edges of the window) says so (`FY26 Q1 (1 of 3 months)`)."""

    fy: int  # 27 for FY27
    q: int  # 1 to 4
    positions: tuple[int, ...]  # positions on the timeline: 0 to 11 are actual months, 12 to 23 forecast months
    actual: int  # how many of its months are actual
    forecast: int  # how many are forecast

    @property
    def name(self) -> str:
        return f"FY{self.fy:02d} Q{self.q}"

    @property
    def is_mixed(self) -> bool:
        return self.actual > 0 and self.forecast > 0

    @property
    def is_complete(self) -> bool:
        return len(self.positions) == 3

    @property
    def label(self) -> str:
        """`FY27 Q1`; `FY27 Q1 (2A + 1F)` when it holds actual and forecast months; `FY26 Q1 (1 of 3 months)` at a window edge."""
        if self.is_mixed:
            return f"{self.name} ({self.actual}A + {self.forecast}F)"
        return self.name if self.is_complete else f"{self.name} ({len(self.positions)} of 3 months)"


def fiscal_groups(actual_months: list[date], forecast_months: list[date]) -> list[FiscalGroup]:
    """Group the 24 months (actual, then forecast) into fiscal quarters, in order. The A and F counts come from the two month lists."""
    months = [*actual_months, *forecast_months]
    out: list[tuple[int, int, list[int]]] = []
    for i, d in enumerate(months):
        fy = (d.year + (1 if d.month >= 10 else 0)) % 100
        q = ((d.month - 10) % 12) // 3 + 1
        if out and out[-1][:2] == (fy, q):
            out[-1][2].append(i)
        else:
            out.append((fy, q, [i]))
    n_actual = len(actual_months)
    return [FiscalGroup(fy, q, tuple(pos), sum(1 for i in pos if i < n_actual), sum(1 for i in pos if i >= n_actual)) for fy, q, pos in out]


@dataclass
class PlRow:
    id: str
    label: str
    level: int
    parent: str | None
    bold: bool = False
    kind: str = "amount"  # "amount" (EUR) or "ratio" (a percentage of two other rows)
    is_cost: bool = False
    account: str | None = None
    ratio: tuple[str, str] | None = None  # (numerator row id, denominator row id)
    actual: list[float] = field(default_factory=list)
    forecast: list[float] = field(default_factory=list)
    compare: list[float | None] | None = None  # per forecast month; None where the compared version has no month
    compare_actual: list[float | None] | None = None  # fiscal-year view only: the compared value of each actual month shown


@dataclass
class PlCell:
    made_of: str
    same_month_last_year: float
    last_actual: float


@dataclass
class PlTable:
    view: str
    scenario_id: str
    scenario_name: str
    compare_name: str | None
    compare_months: list[int]  # the forecast months every account has a compared value for (the 12 months total uses only these)
    actual_months: list[date]
    forecast_months: list[date]
    rows: list[PlRow]
    cells: dict[str, PlCell]  # "<account>|<forecast month index>" and "rev|<month>"
    adjustment_cells: dict[str, list[tuple[int, float]]]
    window_months: list[date] = field(default_factory=list)  # the 12 forecast months of the window, whatever the view shows
    mode: str = "next12"  # "fy" (one fiscal year: its actual and forecast months, against the Budget) or "next12" (the 12 forecast months)
    period_line: str = ""  # the one line above the table: the period, what it holds and what it is compared with
    total_label: str = "Forecast 12m"  # the heading of the total column: "Outlook FY27" in the fiscal-year view
    notice: str | None = None  # why the view is not the one asked for (no Budget exists for the fiscal year yet)
    stored_name: str | None = None  # a published version shown with the figures stored when it was published (4.11c)


@dataclass
class CompareSource:
    name: str
    pl: dict[str, list[float | None]]  # account code -> 12 forecast months (None where the source has no month)
    actual: dict[str, list[float | None]] | None = None  # account code -> the 12 actual months (the fiscal-year view uses its own)


def euro(v: float) -> str:
    sign = "−" if v < 0 else ""
    a = abs(v)
    if a >= 1e6:
        return f"{sign}€{a / 1e6:.1f}M"
    if a >= 1e3:
        return f"{sign}€{round(a / 1e3)}K"
    return f"{sign}€{round(a)}"


def _add(a: list[float], b: list[float]) -> list[float]:
    return [x + y for x, y in zip(a, b, strict=True)]


def _zeros() -> list[float]:
    return [0.0] * N


def build_pl(
    *,
    dims: Dimensions,
    result: ScenarioResult,
    drivers: Drivers,
    actual_pl: dict[str, list[float]],
    actual_sub_by_product: list[list[float]],
    actual_months: list[date],
    forecast_months: list[date],
    view: str,
    compare: CompareSource | None,
    fiscal_year: bool = False,
) -> PlTable:
    """`fiscal_year`: the table holds one fiscal year (the actual and forecast months of the fiscal year of the first forecast month,
    against the Budget of that year) instead of the 12 actual and the 12 forecast months. It is cut from the full table at the end, so
    both views are made by the same rules."""
    accounts = {a.code: a for a in dims.accounts}
    rev_codes = list(dims.revenue_accounts)
    sub_code, usage_code, services_code = rev_codes[0], rev_codes[1], rev_codes[2]
    forecast = result.pl
    op = result.operating

    def acc_actual(code: str) -> list[float]:
        return list(actual_pl[code])

    def acc_forecast(code: str) -> list[float]:
        return list(forecast[code])

    def acc_compare(code: str) -> list[float | None] | None:
        if compare is None:
            return None
        values = compare.pl.get(code) or [None] * N
        return [None if v is None else float(v) for v in values]

    def acc_compare_actual(code: str) -> list[float | None] | None:
        if compare is None or compare.actual is None:
            return None
        values = compare.actual.get(code) or [None] * N
        return [None if v is None else float(v) for v in values]

    rows: list[PlRow] = []
    by_id: dict[str, PlRow] = {}

    def add(row: PlRow) -> PlRow:
        rows.append(row)
        by_id[row.id] = row
        return row

    def account_row(code: str, level: int, parent: str, is_cost: bool) -> PlRow:
        a = accounts[code]
        return add(
            PlRow(
                code,
                a.name,
                level,
                parent,
                is_cost=is_cost,
                account=code,
                actual=acc_actual(code),
                forecast=acc_forecast(code),
                compare=acc_compare(code),
                compare_actual=acc_compare_actual(code),
            )  # fmt: skip
        )

    def total_row(rid: str, label: str, level: int, parent: str | None, codes: list[str], is_cost: bool, bold: bool = False) -> PlRow:
        compare_total = None if compare is None else _combine([acc_compare(c) or [None] * N for c in codes], lambda xs: sum(xs))
        compare_actual_total = (
            None
            if compare is None or compare.actual is None
            else _combine([acc_compare_actual(c) or [None] * N for c in codes], lambda xs: sum(xs))
        )
        return add(
            PlRow(
                rid,
                label,
                level,
                parent,
                bold=bold,
                is_cost=is_cost,
                actual=_sum_lists([acc_actual(c) for c in codes]),
                forecast=_sum_lists([acc_forecast(c) for c in codes]),
                compare=compare_total,
                compare_actual=compare_actual_total,
            )  # fmt: skip
        )

    # ---- revenue
    total_row("rev", "Revenue", 0, None, rev_codes, False, bold=True)
    sub_row = account_row(sub_code, 1, "rev", False)
    sub_row.label = "Subscription"
    for j, product in enumerate(dims.products):
        share = [
            (forecast[sub_code][m] / op.pl[sub_code][m]) if op.pl[sub_code][m] else 1.0 for m in range(N)
        ]  # adjustments to subscription revenue are spread over the products in proportion
        add(
            PlRow(
                f"p{j}",
                product,
                2,
                sub_code,
                actual=list(actual_sub_by_product[j]),
                forecast=[op.sub_by_product[j][m] * share[m] for m in range(N)],
                compare=None,
            )  # fmt: skip
        )
    account_row(usage_code, 1, "rev", False).label = "Usage and overage"
    account_row(services_code, 1, "rev", False).label = "Professional services"

    cost_codes = [a.code for a in dims.accounts if a.kind != "rev"]
    if view == "fn":
        cogs = [c for c in cost_codes if accounts[c].function == "COGS"]
        total_row("cogs", FUNCTION_NAMES["COGS"], 0, None, cogs, True, bold=True)
        for c in cogs:
            account_row(c, 1, "cogs", True)
        _margin_rows(by_id, add)
        opex_functions = [f for f in dims.functions if f != "COGS"]
        opex = [c for c in cost_codes if accounts[c].function != "COGS"]
        total_row("opex", "Operating expenses", 0, None, opex, True, bold=True)
        for f in opex_functions:
            codes = [c for c in cost_codes if accounts[c].function == f]
            total_row(f, FUNCTION_NAMES.get(f, f), 1, "opex", codes, True)
            for c in codes:
                account_row(c, 2, f, True)
    else:
        pay = [c for c in cost_codes if accounts[c].kind == "pay"]
        nonpay = [c for c in cost_codes if accounts[c].kind == "np"]
        total_row("pay", "Payroll costs", 0, None, pay, True, bold=True)
        for c in pay:
            account_row(c, 1, "pay", True)
        total_row("np", "Non-payroll costs", 0, None, nonpay, True, bold=True)
        for c in nonpay:
            account_row(c, 1, "np", True)
        total_row("tc", "Total costs", 0, None, cost_codes, True, bold=True)

    # ---- EBITDA and margin
    eb = add(PlRow("eb", "EBITDA", 0, None, bold=True))
    r = by_id["rev"]
    costs = _sum_lists([acc_actual(c) for c in cost_codes])
    eb.actual = [x - y for x, y in zip(r.actual, costs, strict=True)]
    eb.forecast = [x - y for x, y in zip(r.forecast, _sum_lists([acc_forecast(c) for c in cost_codes]), strict=True)]
    eb.compare = (
        None
        if compare is None
        else _combine(
            [r.compare or [None] * N, _combine([acc_compare(c) or [None] * N for c in cost_codes], sum)], lambda xs: xs[0] - xs[1]
        )
    )
    if compare is not None and compare.actual is not None:
        eb.compare_actual = _combine(
            [
                r.compare_actual or [None] * N,
                _combine([acc_compare_actual(c) or [None] * N for c in cost_codes], sum),
            ],
            lambda xs: xs[0] - xs[1],
        )
    add(PlRow("ebm", "EBITDA margin %", 0, None, kind="ratio", ratio=("eb", "rev"),
              actual=_ratio(eb.actual, r.actual), forecast=_ratio(eb.forecast, r.forecast),
              compare=None if eb.compare is None or r.compare is None else _ratio_opt(eb.compare, r.compare),
              compare_actual=_ratio_opt(eb.compare_actual, r.compare_actual) if eb.compare_actual and r.compare_actual else None,
              ))  # fmt: skip

    cells = _explain(dims, result, drivers, actual_pl, by_id)
    table = PlTable(
        view=view,
        scenario_id=result.id,
        scenario_name=result.name,
        compare_name=compare.name if compare else None,
        compare_months=[m for m in range(N) if by_id["eb"].compare is not None and by_id["eb"].compare[m] is not None] if compare else [],
        actual_months=actual_months,
        forecast_months=forecast_months,
        rows=rows,
        cells=cells,
        adjustment_cells={f"{code}|{m}": entries for (code, m), entries in result.adjustment_cells.items()},
        window_months=list(forecast_months),
    )
    if fiscal_year:
        return _fiscal_year(table)
    table.period_line = f"Next 12 months {month_label(forecast_months[0])} – {month_label(forecast_months[-1])}" + (
        f" vs {compare.name}" if compare else ""
    )
    return table


def fiscal_year_of(d: date) -> int:
    """The calendar year the fiscal year of `d` ends in (October to September: Oct-26 to Sep-27 is FY27 -> 2027)."""
    return d.year + (1 if d.month >= 10 else 0)


def fy_name(d: date) -> str:
    return f"FY{fiscal_year_of(d) % 100:02d}"


def _fiscal_year(table: PlTable) -> PlTable:
    """Cut the 12 + 12 months down to the fiscal year of the first forecast month: the actual months of that year, then its forecast
    months. What is cut away (the older actual months, and the forecast months of the next fiscal year) is not in the view at all."""
    fy = fiscal_year_of(table.forecast_months[0])
    a_idx = [i for i, d in enumerate(table.actual_months) if fiscal_year_of(d) == fy]
    k = sum(1 for d in table.forecast_months if fiscal_year_of(d) == fy)
    for row in table.rows:
        row.actual = [row.actual[i] for i in a_idx]
        row.forecast = row.forecast[:k]
        if row.compare is not None:
            row.compare = row.compare[:k]
        if row.compare_actual is not None:
            row.compare_actual = [row.compare_actual[i] for i in a_idx]
    table.compare_months = [m for m in table.compare_months if m < k]
    table.actual_months = [table.actual_months[i] for i in a_idx]
    table.forecast_months = table.forecast_months[:k]
    table.cells = {key: c for key, c in table.cells.items() if int(key.rsplit("|", 1)[1]) < k}
    table.adjustment_cells = {key: v for key, v in table.adjustment_cells.items() if int(key.rsplit("|", 1)[1]) < k}
    table.mode = "fy"
    table.total_label = f"Outlook {fy_name(table.forecast_months[0])}"
    table.period_line = (
        f"Fiscal year {fy_name(table.forecast_months[0])}: {len(a_idx)} actual + {k} forecast months"
        if a_idx
        else f"Fiscal year {fy_name(table.forecast_months[0])}: {k} forecast months"
    ) + (f" vs {table.compare_name}" if table.compare_name else "")
    return table


def _sum_lists(lists: list[list[float]]) -> list[float]:
    out = _zeros()
    for values in lists:
        out = _add(out, values)
    return out


def _combine(lists: list[list[float | None]], fn) -> list[float | None]:
    """Month by month: fn(values) when every list has a value for the month, otherwise None."""
    out: list[float | None] = []
    for m in range(N):
        values = [x[m] for x in lists]
        out.append(None if any(v is None for v in values) else fn(values))
    return out


def _ratio_opt(numerator: list[float | None], denominator: list[float | None]) -> list[float | None]:
    return [None if n is None or d is None else (n / d * 100 if d else 0.0) for n, d in zip(numerator, denominator, strict=True)]


def _ratio(numerator: list[float], denominator: list[float]) -> list[float]:
    return [n / d * 100 if d else 0.0 for n, d in zip(numerator, denominator, strict=True)]


def _margin_rows(by_id, add):
    """Gross profit and gross margin, from the revenue and cost-of-goods-sold rows already added."""
    gp_id, gp_label, gm_id, gm_label = "gp", "Gross profit", "gm", "Gross margin %"
    r = by_id["rev"]
    cg = by_id["cogs"]
    gp = add(PlRow(gp_id, gp_label, 0, None, bold=True))
    gp.actual = [x - y for x, y in zip(r.actual, cg.actual, strict=True)]
    gp.forecast = [x - y for x, y in zip(r.forecast, cg.forecast, strict=True)]
    gp.compare = None if r.compare is None or cg.compare is None else _combine([r.compare, cg.compare], lambda xs: xs[0] - xs[1])
    gp.compare_actual = (
        None
        if r.compare_actual is None or cg.compare_actual is None
        else _combine([r.compare_actual, cg.compare_actual], lambda xs: xs[0] - xs[1])
    )
    add(PlRow(gm_id, gm_label, 0, None, kind="ratio", ratio=(gp_id, "rev"),
              actual=_ratio(gp.actual, r.actual), forecast=_ratio(gp.forecast, r.forecast),
              compare=None if gp.compare is None or r.compare is None else _ratio_opt(gp.compare, r.compare),
              compare_actual=_ratio_opt(gp.compare_actual, r.compare_actual) if gp.compare_actual and r.compare_actual else None,
              ))  # fmt: skip


# ----------------------------------------------------------------------------- "what it is made of"


def _explain(
    dims: Dimensions,
    result: ScenarioResult,
    d: Drivers,
    actual_pl: dict[str, list[float]],
    by_id: dict[str, PlRow],
) -> dict[str, PlCell]:
    op = result.operating
    forecast = result.pl
    rev_codes = list(dims.revenue_accounts)
    sub_code, usage_code, services_code = rev_codes[0], rev_codes[1], rev_codes[2]
    payroll_dept = {dp.payroll_account: i for i, dp in enumerate(dims.departments)}
    out: dict[str, PlCell] = {}
    for code in [a.code for a in dims.accounts]:
        for m in range(N):
            final = forecast[code][m]
            before = op.pl[code][m]
            if code == sub_code:
                text = f"(Opening ARR {euro(op.bridge['open'][m])} + closing ARR {euro(op.bridge['close'][m])}) ÷ 24 = {euro(before)}" + (
                    f", dollar effect {euro(op.fx['revImp'][m])}" if abs(op.fx["revImp"][m]) >= 0.5 else ""
                )
            elif code == usage_code:
                text = f"{d.usagePct:.1f}% of subscription revenue {euro(op.pl[sub_code][m])} = {euro(before)}"
            elif code == services_code:
                ps = next((i for i, dp in enumerate(dims.departments) if dp.role == "ps"), None)
                avg = (op.dept[ps].open[m] + op.dept[ps].close[m]) / 2 if ps is not None else 0.0
                text = (
                    f"Average services headcount {avg:.1f} × {euro(d.psRate)} per consultant "
                    f"× utilisation index {d.seasUtil[m]:.2f} = {euro(before)}"
                )
            elif code in payroll_dept:
                i = payroll_dept[code]
                res = op.dept[i]
                avg = (res.open[m] + res.close[m]) / 2
                text = f"Average headcount {avg:.1f} × cost per head {euro(res.cph[m])} = {euro(before)}"
            elif code == dims.commission_account:
                text = (
                    f"(New business {euro(op.bridge['nb'][m])} + expansion {euro(op.bridge['exp'][m])}) "
                    f"× {d.people.commission:.1f}% commission "
                    f"= {euro(before)}"
                )
            elif code in d.costs.acc:
                c = d.costs.acc[code]
                if c.method == "pctRev":
                    constant_sub = op.pl[sub_code][m] - op.fx["revImp"][m]  # hosting follows revenue at the reference dollar rate
                    basis = constant_sub * (1 + d.usagePct / 100) if code == dims.hosting_account else sum(op.pl[x][m] for x in rev_codes)
                    text = f"{c.val:.1f}% of revenue {euro(basis)} × seasonality {c.seas[m]:.2f}"
                elif c.method == "perHead":
                    text = f"{euro(c.val)} per head × average headcount × seasonality {c.seas[m]:.2f}"
                else:
                    text = f"Fixed {euro(c.val)} a month × seasonality {c.seas[m]:.2f}"
                if code == dims.hosting_account and abs(op.fx["hostImp"][m]) >= 0.5:
                    text += f", dollar effect {euro(op.fx['hostImp'][m])}"
                one_offs = sum(x.amt for x in d.costs.oneoffs if x.acc == code and x.month == m)
                if one_offs:
                    text += f", one-off {euro(one_offs)}"
                text += f" = {euro(before)}"
            else:
                text = euro(before)
            if abs(final - before) >= 0.5:
                text += f"; after adjustments {euro(final)}"
            out[f"{code}|{m}"] = PlCell(text, actual_pl[code][m], actual_pl[code][N - 1])
    for m in range(N):
        total = by_id["rev"].forecast[m]
        out[f"rev|{m}"] = PlCell(
            f"Subscription {euro(forecast[sub_code][m])} + usage {euro(forecast[usage_code][m])} "
            f"+ services {euro(forecast[services_code][m])} = {euro(total)}",
            by_id["rev"].actual[m],
            by_id["rev"].actual[N - 1],
        )
    return out
