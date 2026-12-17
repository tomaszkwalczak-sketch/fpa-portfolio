"""One baseline series against the drivers that produce the same thing (milestone 4.10e2, FORECAST_STUDIO.md section 5.2).

The statistics and the drivers are at the same level since 4.10e1, so every series has a counterpart: subscription revenue of a region
(its churn), usage revenue (usage as a percent of subscription), services revenue (billing per consultant) and each non-payroll cost
account (its rate). This module reads that counterpart out of the engine's own output and finds the value of its one driver at which the
two views agree. Nothing is saved and no sentence about money is written here beyond the lever's own number: the page's words are in
baseline_api.py.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from engine.core import run_operations
from engine.drivers import Drivers
from engine.state import Dimensions, HistoryState, Operating

STATISTICS_GAP_PCT = 3.0  # the Needs-attention rule's limit; the verdict "agree" uses the same one
MAX_STEPS = 60
TOLERANCE = 1.0  # euros over 12 months: the engine is smooth, so this is far finer than anything shown


@dataclass(frozen=True)
class Lever:
    """The one driver field whose value would have to change."""

    label: str  # "EMEA churn"
    inline: str  # the same, as it reads in the middle of a sentence: "EMEA churn", "usage revenue as a share of subscription"
    low: float  # what the field accepts
    high: float
    linear: bool  # the series total is a straight line of this driver (all but churn, which compounds)
    target: dict[str, str | int]  # where Drivers shows that field
    read: Callable[[Drivers], float]
    write: Callable[[Drivers, float], Drivers]
    show: Callable[[Drivers, float], str]  # the value as the Drivers page writes it: "5.1% a year", "€2,100 a month"


def _copy(d: Drivers) -> Drivers:
    return d.model_copy(deep=True)


def driver_values(op: Operating, dims: Dimensions, key: str) -> list[float]:
    """The 12 monthly values the drivers give for a series, before adjustments (the same figures the P&L's driver view starts from)."""
    code, region = key.split(":", 1)
    if code == dims.revenue_accounts[0] and region in dims.regions:
        r = dims.regions.index(region)
        return [sum(product[m] for product in op.sub_cells[r]) for m in range(12)]
    return list(op.pl[code])


def lever_for(dims: Dimensions, key: str) -> Lever | None:
    """The driver that stands behind a series, or None for an account the drivers do not model one-to-one."""
    code, region = key.split(":", 1)
    sub, usage, services = dims.revenue_accounts
    if code == sub and region in dims.regions:
        r = dims.regions.index(region)

        def write_churn(d: Drivers, v: float) -> Drivers:
            out = _copy(d)
            out.regions[r].churnA = v
            return out

        return Lever(
            f"{region} churn", f"{region} churn", 0.0, 200.0, False,
            {"page": "drivers", "tab": "revenue", "region": r, "field": "churnA"},
            lambda d: d.regions[r].churnA, write_churn, lambda d, v: f"{v:.1f}% a year",
        )  # fmt: skip
    if code == usage:

        def write_usage(d: Drivers, v: float) -> Drivers:
            out = _copy(d)
            out.usagePct = v
            return out

        return Lever(
            "Usage revenue as a share of subscription", "usage revenue as a share of subscription", 0.0, 500.0, True,
            {"page": "drivers", "tab": "revenue", "region": "all", "field": "usagePct"},
            lambda d: d.usagePct, write_usage, lambda d, v: f"{v:.1f}%",
        )  # fmt: skip
    if code == services:

        def write_rate(d: Drivers, v: float) -> Drivers:
            out = _copy(d)
            out.psRate = v
            return out

        return Lever(
            "Services billing per consultant", "services billing per consultant", 0.0, 1e6, True,
            {"page": "drivers", "tab": "revenue", "region": "all", "field": "psRate"},
            lambda d: d.psRate, write_rate, lambda d, v: f"€{v:,.0f} a month",
        )  # fmt: skip
    account = next((a for a in dims.accounts if a.code == code), None)
    if account is None or account.kind != "np":
        return None

    def read_cost(d: Drivers) -> float:
        return d.costs.acc[code].val

    def write_cost(d: Drivers, v: float) -> Drivers:
        out = _copy(d)
        out.costs.acc[code].val = v
        return out

    def show_cost(d: Drivers, v: float) -> str:
        method = d.costs.acc[code].method
        if method == "pctRev":
            return f"{v:.2f}% of revenue"
        return f"€{v:,.0f} {'per head a month' if method == 'perHead' else 'a month'}"

    return Lever(
        f"{account.name} rate", f"the {account.name} rate", 0.0, 1e9, True,
        {"page": "drivers", "tab": "costs", "acc": code},
        read_cost, write_cost, show_cost,
    )  # fmt: skip


@dataclass(frozen=True)
class Solution:
    value: float | None  # None: no value the field accepts closes the gap
    stays: str  # when value is None: "above" or "below": which side of statistics the drivers stay on, at the end of the range nearest it
    best: float  # that nearest 12-month total
    at: float = 0.0  # the end of the range that comes nearest


def _bisect(total_at: Callable[[float], float], low: float, high: float, target: float) -> Solution:
    """Churn: the total falls as churn rises, and the engine's answer is smooth but not a line (churn compounds), so bisection."""
    at_low, at_high = total_at(low), total_at(high)
    if target > at_low + TOLERANCE:
        return Solution(None, "below", at_low, low)
    if target < at_high - TOLERANCE:
        return Solution(None, "above", at_high, high)
    a, b = low, high
    mid = (a + b) / 2
    for _ in range(MAX_STEPS):
        mid = (a + b) / 2
        got = total_at(mid)
        if abs(got - target) <= TOLERANCE:
            break
        if got > target:
            a = mid
        else:
            b = mid
    return Solution(mid, "", target, mid)


def _straight(total_at: Callable[[float], float], low: float, high: float, now: float, target: float) -> Solution | None:
    """Usage, services and costs: the total is a straight line of the driver, so two runs give it."""
    zero = total_at(low)
    probe = now if now > low else low + 1.0
    slope = (total_at(probe) - zero) / (probe - low)
    if abs(slope) < 1e-9:
        return None  # the driver does not move this series at all
    value = low + (target - zero) / slope
    if value < low - 1e-9:
        return Solution(None, "above" if slope > 0 else "below", zero, low)
    if value > high + 1e-9:
        return Solution(None, "below" if slope > 0 else "above", zero + slope * (high - low), high)
    return Solution(max(value, low), "", target, value)


def solve(lever: Lever, history: HistoryState, drivers: Drivers, key: str, target: float) -> Solution | None:
    """The value of the lever at which the drivers' 12-month total for the series equals `target` (the statistics)."""

    def total_at(value: float) -> float:
        return total_of(history, lever.write(drivers, value), key)

    if lever.linear:
        return _straight(total_at, lever.low, lever.high, lever.read(drivers), target)
    return _bisect(total_at, lever.low, lever.high, target)


def verdict(gap_pct: float, drivers: float, low: float, high: float) -> str:
    """agree: within the 3% of the Needs-attention rule AND inside the statistical range; plausible: within the 3% but just outside the
    range, or further apart but inside the range; else high or low."""
    inside = low <= drivers <= high
    if abs(gap_pct) <= STATISTICS_GAP_PCT:
        return "agree" if inside else "plausible"
    if inside:
        return "plausible"
    return "high" if drivers > high else "low"


def total_of(history: HistoryState, drivers: Drivers, key: str) -> float:
    return sum(driver_values(run_operations(history, drivers), history.dims, key))
