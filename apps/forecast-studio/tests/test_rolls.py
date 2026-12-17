"""A saved draft after the monthly roll: every value stays with the calendar month it was typed for (app/rolls.py).

The rules are checked without a database. The database tests simulate a roll: a draft is saved, then marked as saved one month
earlier (which is what the roll does to it), and read again.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pytest
from test_engine import drivers as fixture_drivers
from test_sessions import fake_turnstile, tidy  # noqa: F401  (fixtures)
from test_view_api import session  # noqa: F401  (fixture)

from app import context, rolls
from app.schemas import AckIn, AlignRecord, DraftState
from engine.drivers import Adjustment, CapexOneOff, CostOneOff, Deal

API = "/api/forecast"
SERIES = [float(m) for m in range(1, 13)]  # position m holds m + 1


def typed():
    d = fixture_drivers()
    d.regions[0].monthly = SERIES[:]
    d.regions[0].pipe.created = SERIES[:]
    d.people.depts[0].hires = SERIES[:]
    d.seasNB = SERIES[:]
    d.seasUtil = SERIES[:]
    next(iter(d.costs.acc.values())).seas = SERIES[:]
    d.deals = [Deal(name=f"in {m}", region=0, product=0, arr=1, month=m, prob=50) for m in (0, 5)]
    d.costs.oneoffs = [CostOneOff(acc="6220", month=m, amt=1) for m in (0, 11)]
    d.capex.oneoffs = [CapexOneOff(month=m, amt=1) for m in (1, 2)]
    return d


def todays_defaults():
    d = fixture_drivers()
    d.regions[0].monthly = [100.0 + m for m in range(12)]
    d.regions[0].pipe.created = [200.0 + m for m in range(12)]
    d.people.depts[0].hires = [3.0] * 12
    next(iter(d.costs.acc.values())).py = [0.5] * 12
    return d


def adjustment(**changes) -> Adjustment:
    base = {"id": 1, "acc": "6040", "months": [0, 1, 4], "type": "increase", "amount": 900, "comment": "c"}
    return Adjustment.model_validate({**base, **changes})


def test_months_between():
    assert rolls.months_after(date(2026, 11, 30), date(2026, 12, 31)) == 1
    assert rolls.months_after(date(2026, 11, 30), date(2028, 1, 31)) == 14
    assert rolls.months_after(date(2026, 12, 31), date(2026, 11, 30)) == -1


def test_one_roll_keeps_every_value_with_its_calendar_month():
    before = typed()
    after = rolls.roll_drivers(before, 1, todays_defaults())
    # what was the second month is now the first; the month that enters the window takes today's default
    assert after.regions[0].monthly == [*SERIES[1:], 111.0]
    assert after.regions[0].pipe.created == [*SERIES[1:], 211.0]
    assert after.people.depts[0].hires == [*SERIES[1:], 3.0]
    # seasonality repeats yearly: the month that enters is the same calendar month as the one that left
    cost = next(iter(after.costs.acc.values()))
    assert after.seasNB == after.seasUtil == cost.seas == [*SERIES[1:], 1.0]
    assert cost.py == [0.5] * 12  # "last year" is today's
    assert [(x.name, x.month) for x in after.deals] == [("in 5", 4)]  # the deal of the month that is now actual is gone
    assert [x.month for x in after.costs.oneoffs] == [10]
    assert [x.month for x in after.capex.oneoffs] == [0, 1]
    assert before.regions[0].monthly == SERIES  # the saved draft itself is not changed


def test_no_roll_changes_nothing_and_a_long_absence_leaves_only_defaults_and_seasonality():
    before = typed()
    assert rolls.roll_drivers(before, 0, todays_defaults()) == before
    after = rolls.roll_drivers(before, 14, todays_defaults())
    assert after.regions[0].monthly == [100.0 + m for m in range(12)]
    assert after.people.depts[0].hires == [3.0] * 12
    assert after.seasNB == [*SERIES[2:], *SERIES[:2]]  # 14 months on: two calendar months further
    assert after.deals == [] and after.costs.oneoffs == [] and after.capex.oneoffs == []


def test_adjustments_keep_the_months_that_are_still_forecast():
    a = rolls.roll_adjustment(adjustment(), 1)
    assert a.months == [0, 3] and a.amount == 900  # per month: the amount stays
    total = rolls.roll_adjustment(adjustment(spread="total"), 1)
    assert total.amount == pytest.approx(600)  # 300 a month, two months left
    assert rolls.roll_adjustment(adjustment(spread="total", unit="pct", amount=10), 1).amount == 10
    assert rolls.roll_adjustment(adjustment(months=[0]), 1) is None
    shift = rolls.roll_adjustment(adjustment(type="shift", months=[2, 3], target=6), 2)
    assert shift.months == [0, 1] and shift.target == 4
    assert rolls.roll_adjustment(adjustment(type="shift", months=[3], target=0), 1) is None  # its target month has passed


def test_the_overlap_acknowledgement_moves_and_the_undo_record_moves_with_the_drivers():
    state = DraftState(
        drivers=typed(),
        overrides={"up": typed()},
        align={"base": AlignRecord(factor=2, previous=None, replaced=typed(), appliedAt="2026-12-10T10:00:00Z")},
        acknowledgements=[AckIn(noteId=i, text="t", comment="c") for i in ("ov-6040-2", "ov-6040-0", "gap", "drv-0-churnA")],
        adjustments=[adjustment(months=[0]), adjustment(id=2)],
    )
    after = rolls.roll_state(state, 1, todays_defaults())
    assert after.overrides["up"].regions[0].monthly == after.drivers.regions[0].monthly == [*SERIES[1:], 111.0]
    assert after.align["base"].replaced.regions[0].monthly == [*SERIES[1:], 111.0] and after.align["base"].previous is None
    assert [a.noteId for a in after.acknowledgements] == ["ov-6040-1", "gap", "drv-0-churnA"]
    assert [a.id for a in after.adjustments] == [2]


def test_the_image_copies_every_module_of_the_api():
    """The image names its files one by one, twice: in the Dockerfile and in its ignore file. A module left out of the first
    builds fine and fails at start-up; one left out of the second fails the build."""
    api = Path(__file__).resolve().parents[1] / "api"
    files = [p for folder in ("app", "engine") for p in (api / folder).glob("*.py")]
    modules = [f"apps/forecast-studio/api/{p.relative_to(api).as_posix()}" for p in files]
    copied = (api / "Dockerfile").read_text(encoding="utf-8").split()
    allowed = (api / "Dockerfile.dockerignore").read_text(encoding="utf-8").split()
    assert modules and [m for m in modules if m not in copied or f"!{m}" not in allowed] == []


# ----------------------------------------------------------------------------- on the database: a simulated roll


def previous_month_end(day: date) -> date:
    return day.replace(day=1) - timedelta(days=1)


@pytest.mark.db
def test_a_draft_saved_before_a_roll_is_read_one_month_on(session):  # noqa: F811
    from app import db

    c, headers, token = session
    ctx = context.get()
    d = ctx.defaults.model_dump()
    d["regions"][0]["method"] = "monthly"
    d["regions"][0]["monthly"] = [1000.0 * (m + 1) for m in range(12)]
    d["people"]["depts"][0]["hires"] = SERIES
    d["deals"] = [{"name": "Later", "region": 0, "product": 0, "arr": 5000, "month": 4, "prob": 100}]
    shift = {"id": 1, "acc": "6040", "months": [2, 3], "type": "shift", "amount": 700, "target": 6, "comment": "moved"}
    assert c.put(f"{API}/drafts/current", json={"drivers": d, "adjustments": [shift]}, headers=headers).status_code == 200
    same = c.get(f"{API}/drafts/current", headers=headers).json()
    assert same["asOf"] == ctx.history.as_of.isoformat() and same["drivers"]["regions"][0]["monthly"][3] == 4000

    # the roll: the draft now counts from a month that is one behind. Its stored positions and target date are those of that window
    earlier = previous_month_end(ctx.history.as_of)
    with db.connect() as conn:
        cur = conn.cursor()
        cur.execute("UPDATE [plan].[ForecastVersion] SET AsOfDate = ? WHERE SessionId = ?", earlier, token)
        cur.execute(
            "UPDATE a SET TargetMonth = EOMONTH(a.TargetMonth, -1) FROM [plan].[Adjustment] a "
            "JOIN [plan].[ForecastVersion] v ON v.VersionId = a.VersionId WHERE v.SessionId = ?",
            token,
        )
        conn.commit()

    back = c.get(f"{API}/drafts/current", headers=headers).json()
    assert back["asOf"] == ctx.history.as_of.isoformat()
    monthly = back["drivers"]["regions"][0]["monthly"]
    assert monthly[:11] == [1000.0 * (m + 2) for m in range(11)] and monthly[11] == ctx.defaults.regions[0].monthly[11]
    assert back["drivers"]["people"]["depts"][0]["hires"][:11] == SERIES[1:]
    assert back["drivers"]["deals"][0]["month"] == 3
    assert back["adjustments"][0]["months"] == [1, 2] and back["adjustments"][0]["target"] == 5

    # the page is told which month became an actual, until the visitor closes the notice
    assert back["ui"]["moved"] == [ctx.history.as_of.isoformat()]

    # saving what was read stamps today's month: reading again moves nothing further
    body = {k: back[k] for k in ("asOf", "drivers", "adjustments", "ui")}
    assert c.put(f"{API}/drafts/current", json=body, headers=headers).status_code == 200
    again = c.get(f"{API}/drafts/current", headers=headers).json()
    assert again["drivers"] == back["drivers"] and again["adjustments"] == back["adjustments"]
    assert again["ui"]["moved"] == [ctx.history.as_of.isoformat()]  # still there: it was not closed

    body["ui"] = {**again["ui"], "moved": []}  # "Dismiss"
    assert c.put(f"{API}/drafts/current", json=body, headers=headers).status_code == 200
    assert c.get(f"{API}/drafts/current", headers=headers).json()["ui"]["moved"] == []


@pytest.mark.db
def test_a_page_left_open_over_a_roll_saves_into_the_right_months(session):  # noqa: F811
    c, headers, _ = session
    ctx = context.get()
    d = ctx.defaults.model_dump()
    d["regions"][0]["monthly"] = [1000.0 * (m + 1) for m in range(12)]
    body = {"asOf": previous_month_end(ctx.history.as_of).isoformat(), "drivers": d}
    for _ in range(2):  # the open page keeps sending its old month: the result is the same every time
        assert c.put(f"{API}/drafts/current", json=body, headers=headers).status_code == 200
        stored = c.get(f"{API}/drafts/current", headers=headers).json()
        assert stored["drivers"]["regions"][0]["monthly"][:11] == [1000.0 * (m + 2) for m in range(11)]


def test_the_notice_names_the_months_that_became_actuals():
    saved = date(2026, 11, 30)
    state = DraftState(drivers=typed())
    after = rolls.move_draft(state, saved, date(2026, 12, 31), todays_defaults())
    assert after.ui.moved == [date(2026, 12, 31)] and after.drivers.regions[0].monthly[0] == 2
    # a long absence, over the year end: every month in between
    assert rolls.move_draft(state, saved, date(2027, 2, 28), todays_defaults()).ui.moved == [
        date(2026, 12, 31),
        date(2027, 1, 31),
        date(2027, 2, 28),
    ]
    # a notice that was not closed grows with the next roll; no roll adds nothing
    again = rolls.move_draft(after, date(2026, 12, 31), date(2027, 1, 31), todays_defaults())
    assert again.ui.moved == [date(2026, 12, 31), date(2027, 1, 31)]
    assert rolls.move_draft(state, saved, saved, todays_defaults()) == state
    # a draft with nothing typed in it has nothing to announce; one whose only adjustment is now an actual does
    assert rolls.move_draft(DraftState(), saved, date(2026, 12, 31), todays_defaults()).ui.moved == []
    gone = rolls.move_draft(DraftState(adjustments=[adjustment(months=[0])]), saved, date(2026, 12, 31), todays_defaults())
    assert gone.adjustments == [] and gone.ui.moved == [date(2026, 12, 31)]
