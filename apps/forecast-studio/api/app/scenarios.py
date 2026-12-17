"""The Scenarios page (FORECAST_STUDIO.md section 5.5): the cards, the compare table and the EBITDA bridge.

Pure code: it takes the engine's results and the stored Budget and published series, and has no database access. Every number and
sentence of the page is made here; the browser only formats the numbers.

A "source" is anything that can be a column: a scenario, the Budget or the last published version, as 12 values per window month.
A source may not have every month (the Budget stops at the fiscal year end), and its numbers then cover the months it has.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from engine.calculate import PRESETS, ScenarioResult
from engine.drivers import Drivers
from engine.kpis import CovenantTest, covenant_tests
from engine.state import CovenantSettings, Dimensions, HistoryState

from .attention import month_label
from .schemas import (
    BridgeOut,
    BridgeStepOut,
    CompareColumnOut,
    CompareRowOut,
    CompareViewOut,
    CovenantStatusOut,
    ScenarioCardOut,
)
from .series import VersionSeries, ViewSeries, fiscal_year_end_year

Series = list[float | None]

FUNCTIONS = (
    ("COGS", "Cost of goods sold"),
    ("S&M", "Sales and marketing"),
    ("R&D", "Research and development"),
    ("G&A", "General and administrative"),
)
REVENUE_LABELS = ("Subscription", "Usage and overage", "Professional services")


@dataclass
class Lead:
    """The months of the fiscal year that come before the window (they are actual): added to a column for the fiscal-year view. The
    Budget has its own plan for them."""

    months: list[date]
    pl: dict[str, list[float]]  # account code -> one value per lead month
    cash: list[float]  # month-end balance
    fcf: list[float | None]  # before interest
    interest: list[float | None]


@dataclass
class Source:
    id: str
    name: str
    kind: str  # "scenario", "budget" or "published"
    pl: dict[str, Series]  # account code -> the 12 window months
    arr: Series
    cash: Series  # month-end balance
    headcount: Series
    fcf: Series  # free cash flow before interest, as on Home
    interest: Series
    lead: Lead | None = None  # the fiscal year's months before the window, for the fiscal-year view

    def covered(self, dims: Dimensions) -> list[int]:
        """The window months this source has a P&L for: every account, never a part of one."""
        return [m for m in range(12) if all(self.pl.get(a.code, [None] * 12)[m] is not None for a in dims.accounts)]


def scenario_source(r: ScenarioResult) -> Source:
    return Source(
        id=r.id,
        name=r.name,
        kind="scenario",
        pl={code: list(v) for code, v in r.pl.items()},
        arr=list(r.operating.bridge["close"]),
        cash=list(r.cash.close),
        headcount=list(r.operating.hc_total),
        fcf=list(r.cash.fcf),
        interest=list(r.cash.interest),
    )


def _before_interest(with_interest: Series, interest: Series) -> Series:
    """The database's free cash flow includes interest income; the app's does not (section 4.7)."""
    return [None if f is None or i is None else f - i for f, i in zip(with_interest, interest, strict=True)]


def budget_source(s: ViewSeries, months: Sequence[date]) -> Source:
    source = Source(
        id="budget",
        name=s.budget_name,
        kind="budget",
        pl={code: list(v[12:]) for code, v in s.budget_pl.items()},
        arr=list(s.budget_arr[12:]),
        cash=list(s.budget_cash[12:]),
        headcount=list(s.budget_headcount[12:]),
        fcf=_before_interest(s.budget_fcf_with_interest[12:], s.budget_interest[12:]),
        interest=list(s.budget_interest[12:]),
    )
    have = [m for m, v in enumerate(source.cash) if v is not None]
    if have:  # "Budget FY27", the name Home's chart uses
        source.name = f"{s.budget_name} FY{fiscal_year_end_year(months[have[-1]]) % 100:02d}"
    return source


def published_source(s: ViewSeries) -> Source | None:
    return None if s.last_published is None else version_source(s.last_published, "published")


def version_source(v: VersionSeries, source_id: str = "version") -> Source:
    return Source(
        id=source_id,
        name=v.name,
        kind="published",
        pl={code: list(values) for code, values in v.pl.items()},
        arr=list(v.arr_close),
        cash=list(v.cash_close),
        headcount=list(v.headcount),
        fcf=_before_interest(v.fcf_with_interest, v.interest),
        interest=list(v.interest),
    )


# ----------------------------------------------------------------------------- sums


def _codes(dims: Dimensions, *, kind: str | None = None, function: str | None = None) -> list[str]:
    return [
        a.code
        for a in dims.accounts
        if (kind is None or a.kind == kind) and (function is None or (a.function == function and a.kind != "rev"))
    ]


def _total(source: Source, codes: Sequence[str], months: Sequence[int]) -> float:
    return sum(source.pl[c][m] for c in codes for m in months)  # type: ignore[misc]


def _sum(values: Series, months: Sequence[int]) -> float | None:
    picked = [values[m] for m in months]
    return None if not picked or any(v is None for v in picked) else sum(picked)  # type: ignore[arg-type]


def ebitda_of(source: Source, dims: Dimensions, month: int) -> float | None:
    if any(source.pl[a.code][month] is None for a in dims.accounts):
        return None
    return sum((1 if a.kind == "rev" else -1) * source.pl[a.code][month] for a in dims.accounts)  # type: ignore[operator, misc]


def build_leads(sources: Sequence[Source], ctx) -> bool:
    """Gives every source the months of the fiscal year that lie before the window: the actual months for a scenario and a version,
    the plan for the Budget. False (and nothing set) when the database lacks a value for one of them."""
    first = ctx.history.months[0]
    fy = fiscal_year_end_year(first)
    idx = [i for i, d in enumerate(ctx.actuals.hist_months) if fiscal_year_end_year(d) == fy]
    if not idx:
        return False
    s = ctx.series
    months = [ctx.actuals.hist_months[i] for i in idx]
    codes = [a.code for a in ctx.history.dims.accounts]
    budget_values = [[s.budget_pl.get(c, [None] * 24)[i] for i in idx] for c in codes]
    flows = [(s.actual_fcf_with_interest[i], s.actual_interest[i], s.budget_fcf_with_interest[i], s.budget_interest[i]) for i in idx]
    if any(v is None for values in budget_values for v in values) or any(s.budget_cash[i] is None for i in idx):
        return False
    if any(x is None for f in flows for x in f):
        return False
    actual = Lead(
        months, {c: [ctx.actuals.pl[c][i] for i in idx] for c in codes}, [s.cash_close[i] for i in idx],
        [f[0] - f[1] for f in flows], [f[1] for f in flows],
    )  # fmt: skip
    plan = Lead(
        months, {c: [float(x) for x in v] for c, v in zip(codes, budget_values, strict=True)}, [float(s.budget_cash[i]) for i in idx],
        [f[2] - f[3] for f in flows], [f[3] for f in flows],
    )  # fmt: skip
    for source in sources:
        source.lead = plan if source.kind == "budget" else actual
    return True


def lowest_cash(source: Source, months: Sequence[int]) -> tuple[float, int] | None:
    have = [(source.cash[m], m) for m in months if source.cash[m] is not None]
    return min(have) if have else None  # type: ignore[type-var, return-value]


# ----------------------------------------------------------------------------- covenants


def money_pair(a: float, b: float) -> tuple[str, str]:
    """Two amounts in one style: millions with two decimals, or thousands when millions would print them the same."""

    def millions(v: float) -> str:
        return f"{'−' if v < 0 else ''}€{abs(v) / 1e6:,.2f}M"

    def thousands(v: float) -> str:
        return f"{'−' if v < 0 else ''}€{abs(v) / 1e3:,.0f}K"

    return (thousands(a), thousands(b)) if millions(a) == millions(b) else (millions(a), millions(b))


def _room(share: float) -> str:
    return f"{abs(share) * 100:.1f}% {'to spare' if share >= 0 else 'short'}"


def _checks(test: CovenantTest) -> list[tuple[float, str, str]]:
    """(room as a share of the limit, name of the test, what it measured) for each of the three tests of one quarter."""
    out: list[tuple[float, str, str]] = []
    if test.min_ltm_ebitda:
        share = (test.ltm_ebitda - test.min_ltm_ebitda) / test.min_ltm_ebitda
        value, limit = money_pair(test.ltm_ebitda, test.min_ltm_ebitda)
        out.append((share, "Minimum EBITDA", f"{value} against a minimum of {limit}: {_room(share)}"))
    if test.min_liquidity:
        share = (test.min_cash - test.min_liquidity) / test.min_liquidity
        value, limit = money_pair(test.min_cash, test.min_liquidity)
        out.append((share, "Minimum liquidity", f"{value} against a minimum of {limit}: {_room(share)}"))
    if test.net_leverage is not None and test.max_net_leverage:
        share = (test.max_net_leverage - test.net_leverage) / test.max_net_leverage
        sign = "−" if test.net_leverage < 0 else ""
        value = f"{sign}{abs(test.net_leverage):.2f}×"
        out.append((share, "Net leverage", f"{value} against a maximum of {test.max_net_leverage:.2f}×: {_room(share)}"))
    elif not test.leverage_ok:  # net debt and no EBITDA to measure it against
        out.append((-math.inf, "Net leverage", "net debt with no EBITDA over the last 12 months"))
    return out


def covenant_status(tests: Sequence[CovenantTest]) -> CovenantStatusOut:
    """The same pass or breach as Home (every test of every quarter), and the test with the least room."""
    checks = [(share, i, name, detail, test) for i, test in enumerate(tests) for share, name, detail in _checks(test)]
    if not checks:
        return CovenantStatusOut(status="none", firstBreach=None, tightestTest=None, tightestDetail=None)
    first = next((t for t in tests if not t.ok), None)
    _, _, name, detail, test = min(checks, key=lambda c: (c[0], c[1]))
    return CovenantStatusOut(
        status="pass" if first is None else "breach",
        firstBreach=None if first is None else month_label(first.test_date),
        tightestTest=f"{name}, {month_label(test.test_date)}",
        tightestDetail=detail,
    )


def covenants_of(source: Source, history: HistoryState, cov: CovenantSettings) -> CovenantStatusOut:
    """The actual EBITDA up to the as-of month, then the source's own months: the same test for a scenario, the Budget and a version."""
    eb = [ebitda_of(source, history.dims, m) for m in range(12)]
    return covenant_status(covenant_tests(history.months, history.ebitda_history, eb, source.cash, cov))


# ----------------------------------------------------------------------------- the compare table


def _range_label(months: Sequence[int], dates: Sequence[date]) -> str:
    first, last = month_label(dates[months[0]]), month_label(dates[months[-1]])
    return first if first == last else f"{first} – {last}"


def _column_note(covered: list[int], view: Sequence[int], dates: Sequence[date]) -> str | None:
    if covered == list(view):
        return None
    if not covered:
        return "no months in this period"
    return f"{len(covered)} of {len(view)} months: {_range_label(covered, dates)}"


def compare_view(
    view_id: str,
    view: list[int],
    sources: Sequence[Source],
    history: HistoryState,
    cov: CovenantSettings,
    label: str | None = None,
    note: str | None = None,
    with_lead: bool = False,
) -> CompareViewOut:
    """The table over the window months `view`. A source that has fewer of them shows its own, and says so. With `with_lead` the months of
    the fiscal year before the window (actual, or the Budget's plan) are added to every sum, so the table is the whole fiscal year."""
    dims, dates = history.dims, history.months
    use_lead = with_lead and all(s.lead is not None for s in sources)
    n_lead = len(sources[0].lead.months) if use_lead and sources[0].lead else 0  # type: ignore[union-attr]

    def total(s: Source, codes: Sequence[str], months: Sequence[int]) -> float:
        value = _total(s, codes, months)
        if use_lead:
            value += sum(s.lead.pl[c][i] for c in codes for i in range(n_lead))  # type: ignore[union-attr]
        return value

    def flow(s: Source, name: str, months: Sequence[int]) -> float | None:
        value = _sum(getattr(s, name), months)
        if value is None or not use_lead:
            return value
        lead = getattr(s.lead, name)
        return None if any(v is None for v in lead) else value + sum(lead)

    def lowest(s: Source, months: Sequence[int]) -> tuple[float, date] | None:
        found = lowest_cash(s, months)
        best = None if found is None else (found[0], dates[found[1]])
        if use_lead:
            for i, v in enumerate(s.lead.cash):  # type: ignore[union-attr]
                if best is None or v < best[0]:
                    best = (v, s.lead.months[i])  # type: ignore[union-attr]
        return best
    columns, covered = [], []
    for s in sources:
        have = set(s.covered(dims))
        months = [m for m in view if m in have]
        covered.append(months)
        columns.append(
            CompareColumnOut(
                id=s.id,
                name=s.name,
                kind=s.kind,  # type: ignore[arg-type]
                months=months,
                note=_column_note(months, view, dates),
                covenant=covenants_of(s, history, cov),
            )
        )

    def row(row_id: str, label: str, value, *, level: int = 0, kind: str = "money", note=None) -> CompareRowOut:
        values = [value(s, months) if months else None for s, months in zip(sources, covered, strict=True)]
        notes = [note(s, months) if note and months else None for s, months in zip(sources, covered, strict=True)]
        return CompareRowOut(id=row_id, label=label, level=level, kind=kind, values=values, notes=notes)  # type: ignore[arg-type]

    def head(row_id: str, label: str) -> CompareRowOut:
        blank: list[None] = [None] * len(sources)
        return CompareRowOut(id=row_id, label=label, level=0, kind="head", values=list(blank), notes=list(blank))

    revenue = _codes(dims, kind="rev")
    cogs = _codes(dims, function="COGS")
    costs = [a.code for a in dims.accounts if a.kind != "rev"]

    def rev(s: Source, months: list[int]) -> float:
        return total(s, revenue, months)

    def eb(s: Source, months: list[int]) -> float:
        return rev(s, months) - total(s, costs, months)

    def share(part: float, s: Source, months: list[int]) -> float | None:
        r = rev(s, months)
        return part / r * 100 if r else None

    def at_end(values: str):
        return lambda s, months: getattr(s, values)[months[-1]]

    def end_note(s: Source, months: list[int]) -> str | None:
        return None if months[-1] == view[-1] else month_label(dates[months[-1]])

    def low(s: Source, months: list[int]) -> float | None:
        found = lowest(s, months)
        return None if found is None else found[0]

    def low_note(s: Source, months: list[int]) -> str | None:
        found = lowest(s, months)
        return None if found is None else month_label(found[1])

    def with_interest(s: Source, months: list[int]) -> float | None:
        fcf, interest = flow(s, "fcf", months), flow(s, "interest", months)
        return None if fcf is None or interest is None else fcf + interest

    last = month_label(dates[view[-1]])
    rows = [
        row("revenue", "Revenue", rev),
        *[
            row(f"rev-{code}", label, lambda s, m, c=code: total(s, [c], m), level=1)
            for code, label in zip(dims.revenue_accounts, REVENUE_LABELS, strict=True)
        ],
        row("grossMargin", "Gross margin", lambda s, m: share(rev(s, m) - total(s, cogs, m), s, m), kind="pct"),
        head("byFunction", "Costs by function"),
        *[row(f"fn-{f}", label, lambda s, m, f=f: total(s, _codes(dims, function=f), m), level=1) for f, label in FUNCTIONS],
        head("byType", "Costs by type"),
        row("payroll", "Payroll", lambda s, m: total(s, _codes(dims, kind="pay"), m), level=1),
        row("nonPayroll", "Non-payroll", lambda s, m: total(s, _codes(dims, kind="np"), m), level=1),
        row("totalCosts", "Total costs", lambda s, m: total(s, costs, m)),
        row("ebitda", "EBITDA", eb),
        row("ebitdaMargin", "EBITDA margin", lambda s, m: share(eb(s, m), s, m), kind="pct"),
        row("arr", f"ARR at {last}", at_end("arr"), note=end_note),
        row("headcount", f"Headcount at {last}", at_end("headcount"), kind="count", note=end_note),
        row("lowestCash", "Lowest cash point", low, note=low_note),
        row("cash", f"Cash at {last}", at_end("cash"), note=end_note),
        row("fcf", "Free cash flow before interest", lambda s, m: flow(s, "fcf", m)),
        row("interest", "Interest income", lambda s, m: flow(s, "interest", m), level=1),
        row("fcfWithInterest", "Free cash flow with interest", with_interest),
    ]
    if label is None:
        head = "Next 12 months" if view_id == "next12" else "Same months for all"
        label = f"{head} · {_range_label(view, dates)}"
    return CompareViewOut(id=view_id, label=label, note=note, columns=columns, rows=rows)  # type: ignore[arg-type]


def compare_views(sources: Sequence[Source], history: HistoryState, cov: CovenantSettings, leads: bool = False) -> list[CompareViewOut]:
    """The next 12 months; and, when the Budget stops earlier (it is one fiscal year), two clear views instead of a mixed one: the next
    12 months without the Budget, and the whole fiscal year (the months before the window, then its forecast months) with every column
    over the same months. `leads`: the sources hold the fiscal year's months before the window (`build_leads`)."""
    window = list(range(12))
    dates = history.months
    budget = next((s for s in sources if s.kind == "budget"), None)
    months = budget.covered(history.dims) if budget else []
    if budget is None or months == window:
        return [compare_view("next12", window, sources, history, cov)]
    others = [s for s in sources if s is not budget]
    if not months:
        note = f"There is no {budget.name} for these months, so it is not in the table."
        return [compare_view("next12", window, others, history, cov, note=note)]
    fy = f"FY{fiscal_year_end_year(dates[months[-1]]) % 100:02d}"
    span = _range_label(months, dates)
    ends = month_label(dates[months[-1]])
    note = f"{budget.name} is one fiscal year and ends in {ends}, so it is not in this view. See Fiscal year {fy} for it."
    lead = budget.lead if leads else None
    if lead is not None and lead.months:
        first = month_label(lead.months[0])
        last_lead = month_label(lead.months[-1])
        before = first if first == last_lead else f"{first} – {last_lead}"
        counts = f"{len(lead.months)} actual + {len(months)} forecast months"
        fy_label = f"Fiscal year {fy} · {counts} · {before} and {span} · same months for all"
        verb = "is" if first == last_lead else "are"
        fy_note = f"{before} {verb} actual in every column except {budget.name}, which holds its own plan for them."
    else:
        fy_label = f"Fiscal year {fy} · forecast months {span} · same months for all"
        fy_note = None
    return [
        compare_view("next12", window, others, history, cov, note=note),
        compare_view("budgetMonths", months, sources, history, cov, label=fy_label, note=fy_note, with_lead=lead is not None),
    ]


# ----------------------------------------------------------------------------- the EBITDA bridge


def _bridge_parts(dims: Dimensions) -> list[tuple[str, str, str, list[str], int]]:
    """(id, label, the words of the sentence, accounts, sign on EBITDA). Together they hold every account once."""
    parts = [
        (f"rev-{code}", label, f"{label.lower()} revenue", [code], 1)
        for code, label in zip(dims.revenue_accounts, REVENUE_LABELS, strict=True)
    ]
    parts.append(("payroll", "Payroll", "payroll", _codes(dims, kind="pay"), -1))
    for function, _ in FUNCTIONS:
        codes = [a.code for a in dims.accounts if a.kind == "np" and a.function == function]
        name = "COGS" if function == "COGS" else function
        parts.append((f"np-{function}", f"Non-payroll {name}", f"non-payroll costs in {name}", codes, -1))
    return parts


def round_half_up(value: float) -> int:
    return math.floor(value + 0.5)


def round_to_total(values: Sequence[float], total: int) -> list[int]:
    """Whole numbers that add up to `total` exactly, each less than 1 away from its value (largest remainder).

    `total` must be within 1 of the sum of the values, as the difference of two rounded totals is."""
    floors = [math.floor(v) for v in values]
    short = total - sum(floors)
    order = sorted(range(len(values)), key=lambda i: (-(values[i] - floors[i]), i))
    for i in order[:short]:
        floors[i] += 1
    return floors


def _thousands(value: float) -> str:
    return f"€{abs(value) / 1000:,.0f}K"


def bridge_sentence(from_name: str, to_name: str, change: float, steps: Sequence[tuple[str, float]]) -> str:
    """Written by code (AI comes in 4.8). Every amount in thousands. `steps`: (words, effect on EBITDA).

    The two totals are not repeated here: three amounts rounded one by one would not add up for the reader. They are in the table."""
    if all(abs(amount) < 0.5 for _, amount in steps):
        return f"{to_name} and {from_name} have the same EBITDA, line by line."
    if abs(change) < 500:
        head = f"{to_name} EBITDA is within €1K of {from_name}."
    else:
        head = f"{to_name} EBITDA is {_thousands(change)} {'higher' if change > 0 else 'lower'} than {from_name}."
    moving = sorted((s for s in steps if abs(s[1]) >= 500), key=lambda s: -abs(s[1]))
    if not moving:
        return f"{head} No single line moves it by as much as €1K."

    def effect(words: str, amount: float) -> str:
        return f"{words} ({'adds' if amount > 0 else 'takes away'} {_thousands(amount)})"

    if len(moving) == 1:
        return f"{head} The only driver is {effect(*moving[0])}."
    return f"{head} The biggest driver is {effect(*moving[0])}, then {effect(*moving[1])}."


def bridge(source: Source, target: Source, dims: Dimensions, dates: Sequence[date]) -> BridgeOut:
    """EBITDA of `source`, then what each group of lines does to it, then EBITDA of `target`, over the months both have."""
    both = set(source.covered(dims)) & set(target.covered(dims))
    months = [m for m in range(12) if m in both]
    base = {"fromId": source.id, "toId": target.id, "fromName": source.name, "toName": target.name, "months": months}
    label = _range_label(months, dates) if months else ""
    empty = {**base, "monthsLabel": label, "fromValue": None, "toValue": None, "steps": []}
    if source.id == target.id:
        return BridgeOut(**empty, sentence="Pick two different versions to compare.")
    if not months:
        return BridgeOut(**empty, sentence=f"{source.name} and {target.name} have no forecast month in common, so there is no bridge.")

    parts = _bridge_parts(dims)
    raw = [sign * (_total(target, codes, months) - _total(source, codes, months)) for _, _, _, codes, sign in parts]
    start = sum(ebitda_of(source, dims, m) for m in months)  # type: ignore[misc]
    end = sum(ebitda_of(target, dims, m) for m in months)  # type: ignore[misc]
    from_value, to_value = round_half_up(start), round_half_up(end)
    amounts = round_to_total(raw, to_value - from_value)
    sentence = bridge_sentence(source.name, target.name, end - start, [(p[2], v) for p, v in zip(parts, raw, strict=True)])
    if len(months) < 12:
        sentence = f"Over {label}, the months both have: {sentence}"
    return BridgeOut(
        **base,
        monthsLabel=label,
        fromValue=from_value,
        toValue=to_value,
        steps=[BridgeStepOut(id=p[0], label=p[1], amount=a) for p, a in zip(parts, amounts, strict=True)],
        sentence=sentence,
    )


# ----------------------------------------------------------------------------- the cards


def preset_changes(scenario_id: str, last_month: date) -> list[str]:
    p = PRESETS[scenario_id]
    out = [f"New business × {p['nb']:.2f}", f"Churn × {p['churn']:.2f}", f"Expansion × {p['exp']:.2f}"]
    if p["fx_end"] is not None:
        out.append(f"EUR/USD {p['fx_end']:.2f} by {month_label(last_month)}")
    return out


def differences(base: Drivers, other: Drivers, dims: Dimensions, limit: int = 4) -> list[str]:
    """What a scenario of the visitor's own changes against Base, in a few words for its card."""
    out: list[str] = []
    fields = (("churnA", "churn"), ("expA", "expansion"), ("contrA", "contraction"))
    for name, a, b in zip(dims.regions, base.regions, other.regions, strict=False):
        out += [f"{name} {word}" for key, word in fields if getattr(a, key) != getattr(b, key)]
        if (a.nb, a.monthly, a.pipe, a.method) != (b.nb, b.monthly, b.pipe, b.method):
            out.append(f"{name} new business")
    for dept, a, b in zip(dims.departments, base.people.depts, other.people.depts, strict=False):
        out += [f"{dept.name} {word}" for key, word in (("hires", "hires"), ("attrA", "attrition"), ("cph", "cost per head"))
                if getattr(a, key) != getattr(b, key)]  # fmt: skip
    for code, b in other.costs.acc.items():
        if code in base.costs.acc and base.costs.acc[code] != b:
            out.append(dims.account(code).name)
    pairs = (
        ((base.fx.start, base.fx.end), (other.fx.start, other.fx.end), "EUR/USD"),
        (base.people.merit, other.people.merit, "pay rise"),
        (base.people.commission, other.people.commission, "commission"),
        (base.uplift, other.uplift, "price increase"),
        ((base.capex.pct, base.capex.perHire), (other.capex.pct, other.capex.perHire), "capex rate"),
        (base.costs.oneoffs, other.costs.oneoffs, "one-off costs"),
        (base.capex.oneoffs, other.capex.oneoffs, "capex projects"),
        (base.deals, other.deals, "named deals"),
    )
    out += [word for a, b, word in pairs if a != b]
    if len(out) > limit:
        out = [*out[:limit], f"{len(out) - limit} more"]
    return out or ["The same drivers as Base"]


def cards(
    results: dict[str, ScenarioResult],
    order: Sequence[str],
    base_drivers: Drivers | None,
    defaults: Drivers,
    overrides: dict[str, Drivers],
    last_month: date,
    own: dict[str, Drivers] | None = None,
    dims: Dimensions | None = None,
) -> list[ScenarioCardOut]:
    out = []
    for sid in order:
        r = results[sid]
        follows = sid in ("up", "down") and sid not in overrides
        has_own = sid in overrides
        if sid == "base":
            untouched = base_drivers is None or base_drivers == defaults
            changes = ["Default drivers: the last 12 months"] if untouched else ["Your drivers"]
        elif follows:
            changes = preset_changes(sid, last_month)
        elif own and dims and sid in own:
            changes = differences(base_drivers or defaults, own[sid], dims)
        else:
            changes = ["Its own drivers"]
        out.append(
            ScenarioCardOut(
                id=sid,
                name=r.name,
                follows=follows,
                ownDrivers=has_own,
                changes=changes,
                revenue=r.kpis.revenue,
                ebitda=r.kpis.ebitda,
                lowestCash=r.kpis.lowest_cash,
                lowestCashMonth=r.kpis.lowest_cash_month,
            )
        )
    return out
