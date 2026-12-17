"""The Cash page (FORECAST_STUDIO.md section 5.6), laid out from the engine's results.

Nothing is calculated a second time: the flows are `engine.core.run_cash`'s, the covenant tests are `engine.kpis.covenant_tests`' (the
ones behind Home's red note and the Scenarios compare table). Here they are arranged into rows, rounded for the waterfall and put into
words. Headroom over minimum liquidity is the covenant test's own definition: month-end cash only (the revolving facility is not
counted) minus the limit.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date

from engine.calculate import ScenarioResult
from engine.kpis import CovenantTest, worst_case
from engine.state import CovenantSettings, EngineSettings, HistoryState

from .attention import money, month_label
from .scenarios import FUNCTIONS, Source, money_pair, round_half_up, round_to_total
from .schemas import (
    BridgeStepOut,
    CashKpisOut,
    CashRowOut,
    CashTagOut,
    CashWaterfallOut,
    CovenantCellOut,
    CovenantRowOut,
    CovenantViewOut,
)

WORST = "worst"
WORST_NAME = "Worst case"
FIXED = "It comes from the data and cannot be changed here."


# ----------------------------------------------------------------------------- the derived assumptions


def _days(split: tuple[float, float]) -> float:
    """The average days to payment of a split into "one month later" and "two months later"."""
    return split[0] * 30 + split[1] * 60


def _whole(value: float) -> str:
    return str(round_half_up(value))


def collection_tag(settings: Mapping[str, str], engine: EngineSettings) -> CashTagOut:
    """What the forecast does, next to what the actuals did: the two differ, and the tag says so."""
    used, measured = _days(engine.collect), float(settings["WorkingCapital.DsoDays"])
    first, second = (_whole(share * 100) for share in engine.collect)
    if round_half_up(used) < round_half_up(measured):
        gap = "The forecast collects faster than the actuals did, so cash is on the optimistic side."
    elif round_half_up(used) > round_half_up(measured):
        gap = "The forecast collects slower than the actuals did, so cash is on the cautious side."
    else:
        gap = "The forecast collects as fast as the actuals did."
    return CashTagOut(
        id="collect",
        text=f"Customers pay after ~{_whole(used)} days (actuals {_whole(measured)})",
        tip=(
            f"The forecast collects {first}% of an invoice one month after it is sent and {second}% two months after, about "
            f"{_whole(used)} days. The split is worked out from the last 12 months of actuals, which took {_whole(measured)} days. "
            f"{gap} {FIXED}"
        ),
    )


def tags(settings: Mapping[str, str], engine: EngineSettings) -> list[CashTagOut]:
    first, second = (_whole(share * 100) for share in engine.pay)
    upfront = float(settings["WorkingCapital.UpfrontShare"]) * 100
    days, measured = _whole(_days(engine.pay)), _whole(float(settings["WorkingCapital.DpoDays"]))
    gap = "" if days == measured else f" (actuals {measured})"
    return [
        collection_tag(settings, engine),
        CashTagOut(
            id="pay",
            text=f"Suppliers paid after ~{days} days{gap}",
            tip=(
                f"Non-payroll costs are paid {first}% one month later and {second}% two months later, about {days} days. Over the last "
                f"12 months of actuals it took {measured} days. Payroll is paid in the month. {FIXED}"
            ),
        ),
        CashTagOut(
            id="upfront",
            text=f"{_whole(upfront)}% of ARR billed a year upfront",
            tip=f"Annual contracts billed in advance: the cash arrives before the revenue is booked, mostly around January. {FIXED}",
        ),
        CashTagOut(
            id="tax",
            text=f"Tax {engine.tax_pct * 100:g}% of positive EBITDA",
            tip=f"Cash tax is paid in the month. A month with negative EBITDA pays none. {FIXED}",
        ),
        CashTagOut(
            id="interest",
            text=f"Interest {engine.interest_pct * 100:g}% a year on cash",
            tip=f"Each month earns a twelfth of the yearly rate on the cash it opens with. {FIXED}",
        ),
    ]


# ----------------------------------------------------------------------------- the monthly table and the waterfall


def _flows(r: ScenarioResult) -> list[tuple[str, str, str, list[float]]]:
    """(id, label in the table, label in the waterfall, the 12 signed months) of everything that moves cash, in order."""
    c = r.cash

    def out(values: Sequence[float]) -> list[float]:
        return [0.0 - v for v in values]  # 0 - v, not -v: no "minus zero"

    return [
        ("rc-sub", "Subscriptions", "Subscriptions", list(c.rc_s)),
        ("rc-usage", "Usage and overage", "Usage and overage", list(c.rc_u)),
        ("rc-ps", "Professional services", "Professional services", list(c.rc_p)),
        ("payroll", "Payroll and commissions", "Payroll", out(c.pay)),
        *[(f"sup-{f}", f"Suppliers · {name}", f"Suppliers {f}", out(c.sup[f])) for f, name in FUNCTIONS],
        ("tax", "Taxes", "Taxes", out(c.tax)),
        ("capex", "Capex", "Capex", out(c.capex)),
        ("interest", "Interest income", "Interest", list(c.interest)),
    ]


def rows(r: ScenarioResult) -> list[CashRowOut]:
    c = r.cash
    flows = {key: values for key, _, _, values in _flows(r)}
    labels = {key: label for key, label, _, _ in _flows(r)}
    received = ["rc-sub", "rc-usage", "rc-ps"]
    paid = ["payroll", *[f"sup-{f}" for f, _ in FUNCTIONS], "tax", "capex"]

    def money_row(key: str, label: str, values: Sequence[float], total: float, level: int = 0, bold: bool = False) -> CashRowOut:
        return CashRowOut(id=key, label=label, level=level, kind="money", bold=bold, values=list(values), total=total)

    def head(key: str, label: str) -> CashRowOut:
        return CashRowOut(id=key, label=label, level=0, kind="head", bold=False, values=[None] * 12, total=None)

    def added(keys: Sequence[str]) -> list[float]:
        return [sum(flows[k][m] for k in keys) for m in range(12)]

    got, spent = added(received), added(paid)
    return [
        money_row("opening", "Opening cash", c.open, c.open[0], bold=True),
        head("received", "Cash received"),
        *[money_row(k, labels[k], flows[k], sum(flows[k]), level=1) for k in received],
        money_row("received-total", "Total received", got, sum(got), bold=True),
        head("paid", "Cash paid"),
        *[money_row(k, labels[k], flows[k], sum(flows[k]), level=1) for k in paid],
        money_row("paid-total", "Total paid", spent, sum(spent), bold=True),
        money_row("fcf", "Free cash flow before interest", c.fcf, sum(c.fcf), bold=True),
        money_row("interest", labels["interest"], c.interest, sum(c.interest), level=1),
        money_row("net", "Net cash flow (with interest)", c.net, sum(c.net), bold=True),
        money_row("closing", "Closing cash", c.close, c.close[-1], bold=True),
    ]


def waterfall(r: ScenarioResult) -> CashWaterfallOut:
    """Opening and closing cash rounded to the euro; the steps rounded so that they add up to exactly the difference."""
    flows = _flows(r)
    start, end = round_half_up(r.cash.open[0]), round_half_up(r.cash.close[-1])
    amounts = round_to_total([sum(values) for _, _, _, values in flows], end - start)
    return CashWaterfallOut(
        fromValue=start,
        toValue=end,
        steps=[BridgeStepOut(id=key, label=label, amount=a) for (key, _, label, _), a in zip(flows, amounts, strict=True)],
    )


# ----------------------------------------------------------------------------- KPIs


def headroom_text(value: float) -> str:
    """One way of writing headroom, used by the KPI and by the covenant table."""
    if abs(value) >= 100_000:
        return money(value)
    return f"{'−' if value < 0 else ''}€{abs(value) / 1000:,.0f}K"


def kpis(r: ScenarioResult, history: HistoryState, cov: CovenantSettings, published: Source | None) -> CashKpisOut:
    k = r.kpis
    month = k.lowest_cash_month
    tested = any(max(0, t.month - 2) <= month <= t.month for t in r.covenants)
    end = None if published is None else published.cash[11]
    fcf = None if published is None or any(v is None for v in published.fcf) else sum(published.fcf)  # type: ignore[arg-type]
    return CashKpisOut(
        today=history.cash,
        lowest=k.lowest_cash,
        lowestMonth=month,
        end=k.cash_end,
        publishedName=None if published is None else published.name,
        publishedEnd=end,
        fcf=k.fcf,
        publishedFcf=fcf,
        ebitda=k.ebitda,
        conversion=k.fcf / k.ebitda * 100 if k.ebitda > 0 else None,
        headroom=k.lowest_cash - cov.min_liquidity,
        headroomText=headroom_text(k.lowest_cash - cov.min_liquidity),
        headroomMonth=month,
        headroomTested=tested,
    )


# ----------------------------------------------------------------------------- covenants by quarter


def _lowest_month(cash: Sequence[float], test: CovenantTest) -> int:
    """The month of the quarter's lowest month-end cash: the one the liquidity test measures."""
    return min(range(max(0, test.month - 2), test.month + 1), key=lambda m: (cash[m], m))


def _view(
    key: str,
    name: str,
    picks: Sequence[tuple[tuple[str, CovenantTest], tuple[str, CovenantTest], tuple[str, CovenantTest], bool]],
    results: Mapping[str, ScenarioResult],
    months: Sequence[date],
) -> CovenantViewOut:
    """`picks`: per test date, the (scenario, test) each of the three measures is taken from, and whether the quarter passes."""
    ltm_cells, cash_cells, room_cells, leverage_cells, status_cells = [], [], [], [], []
    for ltm, liquidity, leverage, ok in picks:

        def whose(sid: str) -> list[str]:
            return [results[sid].name] if key == WORST else []

        sid, t = ltm
        if t.min_ltm_ebitda is None:
            value, limit = money(t.ltm_ebitda), None
        else:
            value, floor = money_pair(t.ltm_ebitda, t.min_ltm_ebitda)
            limit = f"minimum {floor}"
        ltm_cells.append(CovenantCellOut(text=value, note=" · ".join([*whose(sid), *([limit] if limit else [])]) or None, ok=t.ltm_ok))

        sid, t = liquidity
        value, floor = money_pair(t.min_cash, t.min_liquidity)
        low = month_label(months[_lowest_month(results[sid].cash.close, t)])
        cash_cells.append(CovenantCellOut(text=value, note=" · ".join([*whose(sid), f"in {low}", f"minimum {floor}"]), ok=t.liquidity_ok))
        room_cells.append(
            CovenantCellOut(text=headroom_text(t.min_cash - t.min_liquidity), note=" · ".join([*whose(sid), f"in {low}"]), ok=None)
        )

        sid, t = leverage
        if t.leverage_ok and (t.net_leverage is None or t.net_leverage <= 0):
            text = "net cash"
        else:
            text = "no EBITDA" if t.net_leverage is None else f"{t.net_leverage:.2f}×"
        note = [*(whose(sid) if text != "net cash" else []), f"maximum {t.max_net_leverage:.2f}×"]
        leverage_cells.append(CovenantCellOut(text=text, note=" · ".join(note), ok=t.leverage_ok))

        status_cells.append(CovenantCellOut(text="Pass" if ok else "Breach", note=None, ok=ok))
    return CovenantViewOut(
        id=key,
        name=name,
        rows=[
            CovenantRowOut(id="ltm", label="EBITDA, last 12 months", cells=ltm_cells),
            CovenantRowOut(id="liquidity", label="Lowest month-end cash", cells=cash_cells),
            CovenantRowOut(id="headroom", label="Headroom over minimum liquidity", cells=room_cells),
            CovenantRowOut(id="leverage", label="Net debt / EBITDA", cells=leverage_cells),
            CovenantRowOut(id="status", label="All three tests", cells=status_cells),
        ],
    )


def covenant_views(results: Mapping[str, ScenarioResult], order: Sequence[str], months: Sequence[date]) -> list[CovenantViewOut]:
    """One view per scenario, then the worst case across them."""
    views = [
        _view(sid, results[sid].name, [((sid, t), (sid, t), (sid, t), t.ok) for t in results[sid].covenants], results, months)
        for sid in order
    ]
    worst = worst_case({sid: results[sid].covenants for sid in order})
    views.append(_view(WORST, WORST_NAME, [(q.ltm, q.liquidity, q.leverage, q.ok) for q in worst], results, months))
    return views
