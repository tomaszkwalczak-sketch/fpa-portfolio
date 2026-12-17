"""KPIs, covenants and checks (FORECAST_STUDIO.md section 4.8)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from .core import cost_total, ebitda, rev_total
from .state import CashResult, CovenantSettings, EngineSettings, HistoryState, N, Operating


@dataclass
class Kpis:
    revenue: float
    ebitda: float
    ebitda_margin: float  # %
    arr_end: float
    lowest_cash: float
    lowest_cash_month: int  # window index
    cash_end: float
    fcf: float
    fcf_pct_of_ebitda: float | None  # % ; None when EBITDA is zero
    gross_margin: float  # %
    headcount_end: float


@dataclass
class CovenantTest:
    test_date: date
    month: int  # window index of the quarter end
    ltm_ebitda: float
    min_ltm_ebitda: float | None
    ltm_ok: bool
    min_cash: float
    min_liquidity: float
    liquidity_ok: bool
    net_leverage: float | None  # None when it cannot be measured (no EBITDA and no net debt)
    max_net_leverage: float
    leverage_ok: bool

    @property
    def ok(self) -> bool:
        return self.ltm_ok and self.liquidity_ok and self.leverage_ok


def kpis(h: HistoryState, pl: dict[str, list[float]], op: Operating, cash: CashResult) -> Kpis:
    rev = sum(rev_total(h, pl))
    eb = sum(ebitda(h, pl))
    cogs = sum(cost_total(h, pl, function="COGS"))
    low = min(range(N), key=lambda i: cash.close[i])  # the first month on a tie
    fcf = sum(cash.fcf)
    return Kpis(
        revenue=rev,
        ebitda=eb,
        ebitda_margin=eb / rev * 100 if rev else 0.0,
        arr_end=op.bridge["close"][N - 1],
        lowest_cash=cash.close[low],
        lowest_cash_month=low,
        cash_end=cash.close[N - 1],
        fcf=fcf,
        fcf_pct_of_ebitda=fcf / eb * 100 if eb else None,
        gross_margin=(rev - cogs) / rev * 100 if rev else 0.0,
        headcount_end=op.hc_total[N - 1],
    )


def covenants(h: HistoryState, pl: dict[str, list[float]], cash: CashResult, s: EngineSettings) -> list[CovenantTest]:
    """The covenant tests of a forecast scenario."""
    return covenant_tests(h.months, h.ebitda_history, ebitda(h, pl), cash.close, s.covenants)


def covenant_tests(
    months: Sequence[date],
    ebitda_history: Sequence[float],
    ebitda_months: Sequence[float | None],
    cash_close: Sequence[float | None],
    cov: CovenantSettings,
) -> list[CovenantTest]:
    """One test per forecast quarter that ends inside the window (fiscal quarters hold the calendar quarters' months).

    `ebitda_months` and `cash_close` hold one value per window month. A scenario has them all; the Budget or a published version may
    stop earlier (None), and a quarter it cannot be tested on is left out rather than tested on part of its numbers.
    """
    eb = list(ebitda_history) + list(ebitda_months)  # history first: index N_hist + m
    n_hist = len(ebitda_history)
    tests: list[CovenantTest] = []
    for m, month_end in enumerate(months):
        if month_end.month % 3 != 0:
            continue
        end = n_hist + m
        last_twelve = eb[max(0, end - 11) : end + 1]
        first = max(0, m - 2)
        quarter_cash = cash_close[first : m + 1]
        if any(v is None for v in last_twelve) or any(v is None for v in quarter_cash):
            continue
        ltm = sum(last_twelve)
        floor = cov.min_ltm_for(month_end)
        min_cash = min(quarter_cash)
        net_debt = -cash_close[m]  # the revolving facility is undrawn, so net debt is minus the cash
        if net_debt <= 0:
            leverage: float | None = net_debt / ltm if ltm > 0 else None
            lev_ok = True  # net cash: nothing to test
        else:
            leverage = net_debt / ltm if ltm > 0 else None
            lev_ok = leverage is not None and leverage <= cov.max_net_leverage
        tests.append(
            CovenantTest(
                test_date=month_end,
                month=m,
                ltm_ebitda=ltm,
                min_ltm_ebitda=floor,
                ltm_ok=floor is None or ltm >= floor,
                min_cash=min_cash,
                min_liquidity=cov.min_liquidity,
                liquidity_ok=min_cash >= cov.min_liquidity,
                net_leverage=leverage,
                max_net_leverage=cov.max_net_leverage,
                leverage_ok=lev_ok,
            )
        )
    return tests


@dataclass
class WorstQuarter:
    """One test date: for each measure the worst value across the scenarios, as (scenario id, that scenario's test)."""

    test_date: date
    ltm: tuple[str, CovenantTest]  # the lowest EBITDA of the last 12 months
    liquidity: tuple[str, CovenantTest]  # the lowest month-end cash of the quarter
    leverage: tuple[str, CovenantTest]  # the highest net debt / EBITDA, a failed test before any passed one
    ok: bool  # no scenario fails any test of this quarter


def worst_case(by_scenario: Mapping[str, Sequence[CovenantTest]]) -> list[WorstQuarter]:
    """The worst case of FORECAST_STUDIO.md section 4.8. Every scenario is tested on the same dates; the first one wins a tie."""

    def leverage_rank(item: tuple[str, CovenantTest]) -> tuple[bool, float]:
        test = item[1]
        return (not test.leverage_ok, test.net_leverage if test.net_leverage is not None else float("-inf"))

    out: list[WorstQuarter] = []
    for tests in zip(*by_scenario.values(), strict=True):
        items = list(zip(by_scenario, tests, strict=True))
        out.append(
            WorstQuarter(
                test_date=tests[0].test_date,
                ltm=min(items, key=lambda x: x[1].ltm_ebitda),
                liquidity=min(items, key=lambda x: x[1].min_cash),
                leverage=max(items, key=leverage_rank),
                ok=all(t.ok for t in tests),
            )
        )
    return out
