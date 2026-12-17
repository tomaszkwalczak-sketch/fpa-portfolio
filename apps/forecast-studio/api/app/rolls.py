"""A draft and the monthly roll.

Drivers and adjustments hold months as positions: 0 is the month after the as-of month. When the actuals move on by `n` months,
a draft saved before has to move with them, so that every value stays with the calendar month it was typed for:

* monthly values (new ARR, pipeline created, hires): the months that became actuals are dropped, and the months that enter the
  window take the default drivers of today;
* seasonality: it repeats every year, so each calendar month keeps its value (the list is rotated); the "last year" pattern kept
  next to a cost seasonality is replaced by today's;
* deals and one-off items: they move with their month, and one whose month is now an actual is removed (it is in the actuals or
  it did not happen);
* adjustments: only the months still forecast remain (a total spread over several months shrinks with them); a shift whose target
  month has passed is removed;
* the overlap note carries a month in its id, so its acknowledgement moves too.

A draft that holds something the visitor typed also remembers which months became actuals (`ui.moved`), for the notice on screen.

Pure functions: no database. `app/drafts.py` calls them when a draft is read, and when a page that was opened before a roll saves.
"""

from __future__ import annotations

import calendar
import re
from datetime import date

from engine.drivers import Adjustment, Drivers

from .schemas import AckIn, DraftState

N = 12


def months_after(earlier: date, later: date) -> int:
    """How many months `later` is after `earlier` (negative when it is before)."""
    return (later.year - earlier.year) * 12 + later.month - earlier.month


def _later(values: list[float], n: int, fill: list[float]) -> list[float]:
    return values[n:] + fill[N - n :] if n < N else list(fill)


def _same_calendar_month(values: list[float], n: int) -> list[float]:
    return values[n % N :] + values[: n % N]


def roll_drivers(d: Drivers, n: int, defaults: Drivers) -> Drivers:
    """`d` as saved `n` months ago, expressed in today's window. `defaults` are today's default drivers."""
    if n <= 0:
        return d
    out = d.model_copy(deep=True)
    for region, today in zip(out.regions, defaults.regions, strict=False):
        region.monthly = _later(region.monthly, n, today.monthly)
        region.pipe.created = _later(region.pipe.created, n, today.pipe.created)
    for dept, today in zip(out.people.depts, defaults.people.depts, strict=False):
        dept.hires = _later(dept.hires, n, today.hires)
    out.seasNB = _same_calendar_month(out.seasNB, n)
    out.seasUtil = _same_calendar_month(out.seasUtil, n)
    for code, cost in out.costs.acc.items():
        cost.seas = _same_calendar_month(cost.seas, n)
        today_cost = defaults.costs.acc.get(code)
        cost.py = list(today_cost.py) if today_cost else _same_calendar_month(cost.py, n)
    out.deals = [x.model_copy(update={"month": x.month - n}) for x in out.deals if x.month >= n]
    out.costs.oneoffs = [x.model_copy(update={"month": x.month - n}) for x in out.costs.oneoffs if x.month >= n]
    out.capex.oneoffs = [x.model_copy(update={"month": x.month - n}) for x in out.capex.oneoffs if x.month >= n]
    return out


def roll_adjustment(a: Adjustment, n: int) -> Adjustment | None:
    """None when nothing of the adjustment is still in the forecast."""
    if n <= 0:
        return a
    months = [m - n for m in a.months if m >= n]
    if not months or (a.type == "shift" and a.target < n):
        return None
    amount = a.amount
    if a.unit == "eur" and a.spread == "total" and a.type != "replace":  # the engine divides the total by the number of months
        amount = a.amount * len(months) / len(a.months)
    return a.model_copy(update={"months": months, "amount": amount, "target": max(0, a.target - n)})


def roll_acknowledgement(ack: AckIn, n: int) -> AckIn | None:
    found = re.fullmatch(r"(ov-.+-)(\d+)", ack.noteId)
    if n <= 0 or not found:
        return ack
    month = int(found.group(2)) - n
    return ack.model_copy(update={"noteId": f"{found.group(1)}{month}"}) if month >= 0 else None


def roll_state[State: DraftState](state: State, n: int, defaults: Drivers) -> State:
    """The whole draft, `n` months later."""
    if n <= 0:
        return state

    def moved(d: Drivers | None) -> Drivers | None:
        return roll_drivers(d, n, defaults) if d else None

    return state.model_copy(
        update={
            "drivers": moved(state.drivers),
            "overrides": {sid: moved(d) for sid, d in state.overrides.items()},
            "custom": [c.model_copy(update={"drivers": moved(c.drivers)}) for c in state.custom],
            "align": {
                sid: record.model_copy(update={"previous": moved(record.previous), "replaced": moved(record.replaced)})
                for sid, record in state.align.items()
            },
            "adjustments": [x for x in (roll_adjustment(a, n) for a in state.adjustments) if x],
            "acknowledgements": [x for x in (roll_acknowledgement(a, n) for a in state.acknowledgements) if x],
        }
    )


def _month_ends(after: date, n: int) -> list[date]:
    """The `n` month-ends that follow the month of `after`."""
    out = []
    for i in range(1, n + 1):
        year, month = divmod(after.year * 12 + after.month - 1 + i, 12)
        out.append(date(year, month + 1, calendar.monthrange(year, month + 1)[1]))
    return out


def move_draft[State: DraftState](state: State, saved_as_of: date, as_of: date, defaults: Drivers) -> State:
    """A draft saved with the actuals through `saved_as_of`, moved to `as_of`, with the months to announce."""
    n = months_after(saved_as_of, as_of)
    if n <= 0:
        return state
    moved = roll_state(state, n, defaults)
    if not (state.drivers or state.overrides or state.custom or state.adjustments):
        return moved  # nothing was typed: there is nothing to tell
    months = sorted({*state.ui.moved, *_month_ends(saved_as_of, n)})[-24:]
    return moved.model_copy(update={"ui": moved.ui.model_copy(update={"moved": months})})
