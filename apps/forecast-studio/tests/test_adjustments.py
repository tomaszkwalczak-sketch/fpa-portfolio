"""Milestone 4.4, adjustments: FS-28 (the four types), FS-29 (what cannot be saved), FS-30 (the preview), FS-31 (overlaps), and
that an adjustment reaches every number it should and leaves no trace once it is gone.

The rules are checked by hand without a database. The database tests go through the API.
"""

from __future__ import annotations

import io
from datetime import date

import pytest
from openpyxl import load_workbook
from pydantic import ValidationError
from test_baseline_api import Level, stored_run  # noqa: F401  (fixture)
from test_drivers_page import calc, scenario
from test_engine import drivers as fixture_drivers
from test_engine_golden import fixture_history
from test_sessions import fake_turnstile, tidy  # noqa: F401  (fixtures)
from test_view_api import session  # noqa: F401  (fixture)

from app import adjustments as rules
from app import attention, context
from engine import Adjustment, calculate, calculate_all
from engine.core import apply_adjustments

API = "/api/forecast"
MONTHS = [date(2026, 12, 31), *[date(2027, m, 28) for m in range(1, 12)]]  # Dec 26 to Nov 27


def adj(**changes) -> Adjustment:
    base = {"id": 1, "acc": "6040", "months": [3], "type": "increase", "amount": 100, "comment": "c"}
    return Adjustment.model_validate({**base, **changes})


# ----------------------------------------------------------------------------- FS-28: the four types in € and %


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"type": "increase", "months": [0, 1, 2], "amount": 30}, [130, 230, 330, 400]),  # € per month, a range
        ({"type": "increase", "months": [0, 2], "amount": 30, "spread": "total"}, [115, 200, 315, 400]),  # € total, picked
        ({"type": "decrease", "months": [1, 3], "amount": 50}, [100, 150, 300, 350]),
        ({"type": "decrease", "months": [0, 1, 2, 3], "amount": 100, "spread": "total"}, [75, 175, 275, 375]),
        ({"type": "increase", "unit": "pct", "months": [0, 3], "amount": 10}, [110, 200, 300, 440]),  # % of each month
        ({"type": "decrease", "unit": "pct", "months": [1, 2], "amount": 25}, [100, 150, 225, 400]),
        ({"type": "replace", "months": [0, 3], "amount": 70}, [70, 200, 300, 70]),
        ({"type": "shift", "months": [0, 1], "amount": 40, "target": 3}, [60, 160, 300, 480]),  # € from each month
        ({"type": "shift", "unit": "pct", "months": [0, 2], "amount": 50, "target": 1}, [50, 400, 150, 400]),
    ],
)
def test_the_four_types_by_hand(changes, expected):
    pl = {"X": [100.0, 200.0, 300.0, 400.0]}
    after, _ = apply_adjustments(pl, [adj(acc="X", **changes)])
    assert after["X"] == pytest.approx(expected)
    if changes["type"] == "shift":
        assert sum(after["X"]) == pytest.approx(sum(pl["X"]))  # timing only


def test_percent_is_of_the_driver_forecast_and_adjustments_add_up():
    pl = {"X": [200.0]}
    both = [adj(acc="X", months=[0], type="increase", unit="pct", amount=10), adj(id=2, acc="X", months=[0], amount=5)]
    assert apply_adjustments(pl, both)[0]["X"] == pytest.approx([225])
    assert apply_adjustments(pl, both[::-1])[0]["X"] == pytest.approx([225])  # the order does not matter
    replaced = [adj(acc="X", months=[0], type="replace", amount=70), adj(id=2, acc="X", months=[0], amount=10)]
    assert apply_adjustments(pl, replaced)[0]["X"] == pytest.approx([80])


# ----------------------------------------------------------------------------- FS-29: what cannot be saved


def test_a_blank_reason_is_refused_and_a_reason_is_trimmed():
    with pytest.raises(ValidationError):
        adj(comment="   ")
    assert adj(comment="  audit fee  ").comment == "audit fee"


def test_two_replace_adjustments_on_one_account_and_month_clash():
    first = adj(type="replace", months=[2, 3])
    second = adj(id=2, type="replace", months=[3, 4])
    assert rules.replace_clash([first, second]) == ("6040", 3)
    assert rules.clash_message("Marketing Programs", date(2027, 3, 31)) == (
        "Marketing Programs, Mar 27 already has a replace adjustment: edit or delete it first."
    )
    assert rules.replace_clash([first, adj(id=2, type="replace", months=[4])]) is None  # other months
    assert rules.replace_clash([first, adj(id=2, acc="6220", type="replace", months=[3])]) is None  # another account
    assert rules.replace_clash([first, adj(id=2, type="replace", months=[3], on=False)]) is None  # switched off
    assert rules.replace_clash([first, adj(id=2, type="increase", months=[3])]) is None  # replace and "+" may stay


def test_what_the_person_is_told_before_saving_on_top_of_others():
    plus = adj(id=2, months=[3], amount=10)
    replace = adj(id=3, type="replace", months=[3], amount=70)
    assert rules.warnings(adj(months=[3]), [plus], MONTHS) == ["Another adjustment also changes Mar 27: the amounts add up."]
    assert rules.warnings(adj(type="replace", months=[3]), [plus], MONTHS) == [
        "Another adjustment also changes Mar 27: the month ends at your new value plus that change."
    ]
    assert rules.warnings(adj(months=[3], unit="pct"), [replace], MONTHS) == [
        "Mar 27 also has a replace adjustment: your change comes on top of the new value."
        " A % is taken of the driver forecast, not of the new value."
    ]
    assert rules.warnings(adj(months=[4]), [plus, replace], MONTHS) == []
    assert rules.warnings(adj(months=[3]), [adj(id=2, months=[3], on=False)], MONTHS) == []


def test_a_line_may_reach_zero_but_not_go_below_it():
    history, settings = fixture_history()
    d = fixture_drivers()
    account = history.dims.account("6040")
    none = calculate_all(history, d, [], settings)
    value = calculate(history, d, [], settings).pl["6040"][3]
    to_zero = calculate_all(history, d, [adj(type="replace", amount=0)], settings)
    assert rules.below_zero_message(none, to_zero, "6040", account.name, history.months) is None
    below = [adj(type="decrease", amount=value + 1)]
    after = calculate_all(history, d, below, settings)
    message = rules.below_zero_message(none, after, "6040", account.name, history.months)
    assert message.startswith(f"This would take {account.name} below zero in ") and message.endswith("scenario).")
    assert {(n.account, n.month) for n in rules.negatives(after, below)} == {("6040", 3)}
    assert rules.negatives(none, []) == []


# ----------------------------------------------------------------------------- FS-31: overlaps include the month a shift lands in


def test_a_shift_target_overlaps_like_any_other_month():
    shift = adj(type="shift", months=[0], target=3)
    items = attention.overlaps([shift, adj(id=2, months=[3])], {"6040": "Marketing Programs"}, MONTHS)
    assert [(i.id, i.text, i.target) for i in items] == [
        ("ov-6040-3", "Two adjustments both change 6040 Marketing Programs in Mar 27", {"page": "adjust", "acc": "6040", "at": 3})
    ]
    assert attention.overlaps([shift, adj(id=2, months=[2])], {}, MONTHS) == []


def test_the_words_of_an_adjustment():
    assert rules.change_text(adj(type="decrease", unit="pct", amount=5), MONTHS) == "−5%"
    assert rules.change_text(adj(amount=5000), MONTHS) == "+€5,000 a month"
    assert rules.change_text(adj(amount=15000, spread="total"), MONTHS) == "+€15,000 in total"
    assert rules.change_text(adj(type="replace", amount=20000), MONTHS) == "set to €20,000 a month"
    assert rules.change_text(adj(type="shift", unit="pct", amount=20, months=[0], target=6), MONTHS) == "move 20% to Jun 27"
    assert rules.months_text([1, 2, 3], MONTHS) == "Jan 27 – Mar 27"
    assert rules.months_text([3, 1], MONTHS) == "Jan 27, Mar 27"
    assert rules.months_text(list(range(12)), MONTHS) == "all 12 months"


# ----------------------------------------------------------------------------- through the API


def preview(c, headers, candidate: dict, **body) -> dict:
    r = c.post(f"{API}/adjustments/preview", json={"candidate": candidate, **body}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def item(**changes) -> dict:
    return {"id": 1, "acc": "6040", "months": [3, 4], "type": "increase", "amount": 25000, "comment": "campaign", **changes}


@pytest.mark.db
def test_the_preview_is_what_saving_would_give(session):  # noqa: F811
    c, headers, _ = session
    without = calc(c, headers)
    with_it = calc(c, headers, adjustments=[item()])
    p = preview(c, headers, item())
    assert p["account"] == "6040" and p["problem"] is None and p["warnings"] == []
    assert p["before"] == without["detail"]["pl"]["6040"] and p["after"] == with_it["detail"]["pl"]["6040"]
    change = scenario(with_it, "base")["kpis"]["ebitda"] - scenario(without, "base")["kpis"]["ebitda"]
    assert p["ebitdaEffect"] == pytest.approx(change) == pytest.approx(-50000)
    # editing: "before" is the list without the one being edited, so changing 25,000 to 10,000 is shown from the plain forecast
    edited = preview(c, headers, item(amount=10000), adjustments=[item()], replacing=1)
    assert edited["before"] == p["before"] and edited["ebitdaEffect"] == pytest.approx(-20000)
    # the preview works before the reason is typed only because the page sends a placeholder; a blank one is refused
    assert c.post(f"{API}/adjustments/preview", json={"candidate": item(comment=" ")}, headers=headers).status_code == 422
    assert c.post(f"{API}/adjustments/preview", json={"candidate": item(acc="9999")}, headers=headers).status_code == 422
    assert c.post(f"{API}/adjustments/preview", json={"candidate": item()}).status_code == 401


@pytest.mark.db
def test_a_second_replace_and_a_line_below_zero_are_refused(session):  # noqa: F811
    c, headers, _ = session
    months = context.get().history.months
    first = item(type="replace", months=[3], amount=1000)
    second = item(id=2, type="replace", months=[2, 3], amount=2000)
    p = preview(c, headers, second, adjustments=[first])
    month = attention.month_label(months[3])
    assert p["problem"] == f"Marketing Programs, {month} already has a replace adjustment: edit or delete it first."
    assert preview(c, headers, first, adjustments=[first], replacing=1)["problem"] is None  # editing itself
    assert preview(c, headers, item(id=2, type="replace", months=[5]), adjustments=[first])["problem"] is None
    plus = preview(c, headers, item(id=2, months=[3], amount=10), adjustments=[first])
    assert plus["problem"] is None and plus["after"][3] == pytest.approx(1010) and "on top of the new value" in plus["warnings"][0]

    # saving the draft refuses the pair too, and keeps what was there
    assert c.put(f"{API}/drafts/current", json={"adjustments": [first]}, headers=headers).status_code == 200
    r = c.put(f"{API}/drafts/current", json={"adjustments": [first, second]}, headers=headers)
    assert r.status_code == 422 and r.json()["message"] == p["problem"]
    assert len(c.get(f"{API}/drafts/current", headers=headers).json()["adjustments"]) == 1

    below = preview(c, headers, item(type="decrease", months=[3], amount=1_000_000_000))
    assert below["problem"].startswith("This would take Marketing Programs below zero in ")
    answer = calc(c, headers, adjustments=[item(type="decrease", months=[3], amount=1_000_000_000)])
    assert {n["scenario"] for n in answer["negatives"]} == {"base", "up", "down"}
    assert all(n["account"] == "6040" and n["month"] == 3 for n in answer["negatives"])
    assert calc(c, headers)["negatives"] == []


@pytest.mark.db
def test_an_adjustment_reaches_every_number_and_leaves_no_trace(session, stored_run):  # noqa: F811
    c, headers, _ = session
    stored_run(Level(1.2))
    plain = calc(c, headers)
    revenue = item(id=1, acc="4010", months=[0, 1, 2], amount=40000, comment="signed contract")
    cost = item(id=2, type="decrease", unit="pct", amount=5, months=[0, 5], comment="vendor saving")
    adjusted = calc(c, headers, adjustments=[revenue, cost])

    # the effect of each adjustment, read from the cells as the page does, adds up to the change of EBITDA
    effect: dict[int, float] = {}
    for key, entries in adjusted["detail"]["adjustmentCells"].items():
        sign = 1 if key.split("|")[0] == "4010" else -1
        for e in entries:
            effect[e["id"]] = effect.get(e["id"], 0.0) + sign * e["amount"]
    before_k, after_k = scenario(plain, "base")["kpis"], scenario(adjusted, "base")["kpis"]
    assert effect[1] == pytest.approx(120000) and effect[2] > 0
    assert after_k["ebitda"] - before_k["ebitda"] == pytest.approx(effect[1] + effect[2])
    assert after_k["revenue"] - before_k["revenue"] == pytest.approx(120000)
    assert after_k["arrEnd"] == before_k["arrEnd"]  # ARR comes from the drivers
    assert after_k["cashEnd"] > before_k["cashEnd"]
    # the covenant rules move; every scenario gets the adjustment (the Baseline comparison leaves adjustments out: test_baseline_page.py)
    assert scenario(adjusted, "base")["covenants"][0]["ltmEbitda"] > scenario(plain, "base")["covenants"][0]["ltmEbitda"]
    for sid in ("up", "down"):
        assert scenario(adjusted, sid)["kpis"]["revenue"] - scenario(plain, sid)["kpis"]["revenue"] == pytest.approx(120000)

    # P&L screen and Excel show the same numbers, and the notes say what was changed in words
    pl = c.post(f"{API}/pl", json={"adjustments": [revenue, cost], "compare": "none"}, headers=headers).json()
    rows = {r["id"]: r for r in pl["rows"]}
    assert sum(rows["rev"]["forecast"]) == pytest.approx(after_k["revenue"])
    assert sum(rows["eb"]["forecast"]) == pytest.approx(after_k["ebitda"])
    assert [e["id"] for e in pl["adjustmentCells"]["4010|0"]] == [1]
    assert c.put(f"{API}/drafts/current", json={"adjustments": [revenue, cost]}, headers=headers).status_code == 200
    book = load_workbook(io.BytesIO(c.get(f"{API}/export/pl.xlsx", params={"compare": "none"}, headers=headers).content))
    sheet = book["P&L"]
    total = next(i for i in range(1, sheet.max_row + 1) if sheet.cell(row=i, column=1).value == "Revenue")
    numbers = [sheet.cell(row=total, column=col).value for col in range(2, sheet.max_column + 1)]
    assert any(isinstance(v, (int, float)) and v == pytest.approx(rows["rev"]["forecast"][0]) for v in numbers)
    notes = [[cell.value for cell in row] for row in book["Notes"].iter_rows()]
    words = " | ".join(str(v) for row in notes for v in row if v)
    assert "4010 Subscription Revenue" in words and "+€40,000 a month" in words and "signed contract (Manual)" in words
    assert "−5%" in words and "vendor saving" in words

    # switched off, it changes nothing; deleted, the numbers are exactly the earlier ones
    off = calc(c, headers, adjustments=[{**revenue, "on": False}, {**cost, "on": False}])
    assert off["detail"]["pl"] == plain["detail"]["pl"] and off["scenarios"] == plain["scenarios"]
    assert c.put(f"{API}/drafts/current", json={"adjustments": []}, headers=headers).status_code == 200
    saved = c.get(f"{API}/drafts/current", headers=headers).json()
    assert saved["adjustments"] == []
    again = calc(c, headers, adjustments=saved["adjustments"])
    assert again["detail"] == plain["detail"] and again["scenarios"] == plain["scenarios"]


@pytest.mark.db
def test_every_kind_of_adjustment_survives_a_reload_unchanged(session):  # noqa: F811
    c, headers, _ = session
    kinds = [
        item(id=1, months=[0, 4, 7], amount=1234.56, spread="total", where="All departments"),
        item(id=2, type="decrease", unit="pct", amount=2.5, months=[1, 2], where="Marketing"),
        item(id=3, acc="6220", type="replace", amount=0, months=[8], on=False),
        item(id=4, acc="4030", type="shift", amount=500, months=[2, 3], target=9, where="DACH"),
    ]
    assert c.put(f"{API}/drafts/current", json={"adjustments": kinds}, headers=headers).status_code == 200
    back = c.get(f"{API}/drafts/current", headers=headers).json()["adjustments"]
    for sent, got in zip(kinds, back, strict=True):
        assert {k: got[k] for k in sent} == sent
    assert calc(c, headers, adjustments=back)["detail"]["pl"] == calc(c, headers, adjustments=kinds)["detail"]["pl"]
