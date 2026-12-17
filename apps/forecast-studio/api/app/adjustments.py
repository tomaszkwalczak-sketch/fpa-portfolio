"""Adjustments (FORECAST_STUDIO.md 4.5 and 5.4): the check of one before it is saved, the "replace" conflict and its words.

Increase, decrease and shift add up when two of them touch the same cell. "Replace" sets a value, so two of them on one account and
month contradict each other: the second one is refused. Everything here is pure (no database).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from engine.calculate import ScenarioResult
from engine.drivers import Adjustment

from .attention import month_label

BELOW_ZERO = -0.005  # half a cent: a line brought to exactly zero is not "below zero"


@dataclass(frozen=True)
class Negative:
    scenario: str
    account: str
    month: int


def replace_clash(adjustments: Iterable[Adjustment]) -> tuple[str, int] | None:
    """(account, month) that two switched-on "replace" adjustments both set, or None."""
    seen: set[tuple[str, int]] = set()
    for a in adjustments:
        if not a.on or a.type != "replace":
            continue
        for m in sorted(a.months):
            if (a.acc, m) in seen:
                return a.acc, m
            seen.add((a.acc, m))
    return None


def clash_message(name: str, month: date) -> str:
    return f"{name}, {month_label(month)} already has a replace adjustment: edit or delete it first."


def negatives(results: dict[str, ScenarioResult], adjustments: list[Adjustment]) -> list[Negative]:
    """Cells below zero in accounts that switched-on adjustments change, in every scenario."""
    accounts = sorted({a.acc for a in adjustments if a.on})
    return [
        Negative(sid, acc, m)
        for sid, result in results.items()
        for acc in accounts
        if acc in result.pl
        for m, v in enumerate(result.pl[acc])
        if v < BELOW_ZERO
    ]


def below_zero_message(
    before: dict[str, ScenarioResult], after: dict[str, ScenarioResult], acc: str, name: str, months: list[date]
) -> str | None:
    """The first cell that the new adjustment pushes (further) below zero, in any scenario."""
    for sid, result in after.items():
        for m, v in enumerate(result.pl[acc]):
            if v < BELOW_ZERO and v < before[sid].pl[acc][m] + BELOW_ZERO:
                return f"This would take {name} below zero in {month_label(months[m])} ({result.name} scenario)."
    return None


def _list(indexes: Iterable[int], months: list[date]) -> str:
    return ", ".join(month_label(months[m]) for m in sorted(indexes))


def warnings(candidate: Adjustment, others: list[Adjustment], months: list[date]) -> list[str]:
    """What the person should know before saving on top of other adjustments of the same account."""
    same = [a for a in others if a.on and a.acc == candidate.acc]
    replaced = set().union(*(set(a.months) for a in same if a.type == "replace"))
    changed = set().union(*(a.touched() for a in same if a.type != "replace"))
    out = []
    if candidate.type == "replace":
        both = candidate.touched() & changed
        if both:
            out.append(f"Another adjustment also changes {_list(both, months)}: the month ends at your new value plus that change.")
        return out
    on_replaced = candidate.touched() & replaced
    if on_replaced:
        note = " A % is taken of the driver forecast, not of the new value." if candidate.unit == "pct" else ""
        out.append(f"{_list(on_replaced, months)} also has a replace adjustment: your change comes on top of the new value.{note}")
    both = (candidate.touched() & changed) - on_replaced
    if both:
        out.append(f"Another adjustment also changes {_list(both, months)}: the amounts add up.")
    return out


def months_text(indexes: list[int], months: list[date]) -> str:
    ordered = sorted(indexes)
    if len(ordered) == len(months):
        return f"all {len(months)} months"
    if len(ordered) > 1 and ordered[-1] - ordered[0] == len(ordered) - 1:
        return f"{month_label(months[ordered[0]])} – {month_label(months[ordered[-1]])}"
    return _list(ordered, months)


def change_text(a: Adjustment, months: list[date]) -> str:
    """The change in words, the same as on the Adjust page: "−5%", "+€5,000 a month", "move 20% to Jun 27"."""
    if a.type == "replace":
        return f"set to €{a.amount:,.0f} a month"
    if a.unit == "pct":
        size = f"{a.amount:g}%"
    else:
        size = f"€{a.amount:,.0f} {'in total' if a.spread == 'total' else 'a month'}"
    if a.type == "shift":
        return f"move {size} to {month_label(months[a.target])}"
    return f"{'+' if a.type == 'increase' else '−'}{size}"
