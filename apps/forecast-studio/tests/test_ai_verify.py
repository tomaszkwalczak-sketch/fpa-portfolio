"""The checker of AI text (FS-49): crafted good and bad output, no database and no AI.

The facts are those of a small forecast against the Budget: EBITDA lower, revenue higher, payroll higher (which hurts EBITDA),
marketing lower (which helps), ARR higher."""

from __future__ import annotations

import pytest

from app.ai_verify import Fact, check, check_text

FACTS = {
    f.id: f
    for f in (
        Fact("rev", "revenue", ("€36,200K",), ("revenue",)),
        Fact("rev_d", "revenue", ("€300K", "0.8%"), ("revenue",), change=1),
        Fact("eb", "ebitda", ("€4,480K", "12.4%"), ("ebitda",)),
        Fact("eb_d", "ebitda", ("€410K", "8.4%"), ("ebitda",), change=-1),
        Fact("pay_d", "payroll", ("€650K", "3.1%"), ("payroll",), change=1, effect=-1),
        Fact("mkt_d", "marketing", ("€120K",), ("marketing",), change=-1, effect=1),
        Fact("arr", "arr", ("€35,700K",), ("arr",)),
        Fact("arr_d", "arr", ("€900K",), ("arr",), change=1),
        Fact("margin_d", "margin", ("1.2pp",), ("margin",), change=-1),
        Fact("cash_low", "cash", ("€21,400K", "Dec 26"), ("cash",)),
        Fact("flat_d", "capex", ("€0K",), ("capex",), change=0),
    )
}
PERIODS = ("Dec 26", "Sep 27", "FY27", "Q1", "12 months")


def codes(text: str, *ids: str) -> list[str]:
    return sorted({p.code for p in check_text(text, [FACTS[i] for i in ids], PERIODS)})


GOOD = [
    ("Revenue over the next 12 months is €36,200K, €300K higher than Budget (0.8%).", ("rev", "rev_d")),
    ("EBITDA of €4,480K is €410K lower than Budget, a margin of 12.4%.", ("eb", "eb_d")),
    ("EBITDA is lower than Budget, by €410K.", ("eb_d",)),
    ("EBITDA is down €410K, because payroll is €650K higher.", ("eb_d", "pay_d")),
    ("Payroll takes away €650K and marketing adds €120K.", ("pay_d", "mkt_d")),
    ("Payroll lowers EBITDA by €650K.", ("pay_d",)),
    ("Marketing spend is €120K lower, which helps EBITDA.", ("mkt_d",)),
    ("EBITDA falls by €410K on €300K more revenue.", ("eb_d", "rev_d")),
    ("EBITDA is €410K below Budget while revenue is €300K above it.", ("eb_d", "rev_d")),
    ("ARR grows by €900K to €35,700K by Sep 27.", ("arr", "arr_d")),
    ("The margin is 1.2pp lower in FY27.", ("margin_d",)),
    ("Cash is lowest in Dec 26, at €21,400K.", ("cash_low",)),
    ("Payroll is +€650K against Budget.", ("pay_d",)),
    ("EBITDA is −€410K against Budget.", ("eb_d",)),
    ("Revenue shows an increase of €300K.", ("rev_d",)),
    ("Payroll costs rose by 3.1% in Q1.", ("pay_d",)),
    ("Marketing saves €120K.", ("mkt_d",)),
    ("Payroll is a €650K headwind.", ("pay_d",)),
    ("In short, revenue of €36,200K makes up the plan.", ("rev",)),
]


@pytest.mark.parametrize("text, ids", GOOD)
def test_correct_text_passes(text, ids):
    assert check_text(text, [FACTS[i] for i in ids], PERIODS) == []


WRONG_DIRECTION = [
    ("EBITDA is €410K higher than Budget.", ("eb_d",)),
    ("EBITDA is up €410K.", ("eb_d",)),
    ("EBITDA shows an increase of €410K.", ("eb_d",)),
    ("EBITDA is €410K more than Budget.", ("eb_d",)),
    ("This adds €410K to EBITDA.", ("eb_d",)),
    ("Revenue is €300K lower than Budget.", ("rev_d",)),
    ("Revenue is down 0.8%.", ("rev_d",)),
    ("Revenue shows a decrease of €300K.", ("rev_d",)),
    ("Revenue is €300K less than Budget.", ("rev_d",)),
    ("Revenue takes away €300K.", ("rev_d",)),
    ("Payroll adds €650K.", ("pay_d",)),  # a higher cost does not add to EBITDA
    ("Payroll is €650K lower.", ("pay_d",)),
    ("Payroll raises EBITDA by €650K.", ("pay_d",)),
    ("Marketing takes away €120K.", ("mkt_d",)),
    ("Marketing spend is €120K higher.", ("mkt_d",)),
    ("EBITDA is higher than Budget, by €410K.", ("eb_d",)),
    ("EBITDA is higher than Budget, with revenue €300K higher.", ("eb_d", "rev_d")),  # the headline claim has no figure of its own
    ("EBITDA of €4,480K is up on Budget.", ("eb", "eb_d")),
    ("ARR falls to €35,700K.", ("arr", "arr_d")),
    ("Payroll is −€650K against Budget.", ("pay_d",)),
    ("EBITDA is +€410K against Budget.", ("eb_d",)),
    ("Capex is €0K higher.", ("flat_d",)),
    ("Payroll savings of €650K help.", ("pay_d",)),
    ("Marketing overspends by €120K.", ("mkt_d",)),
    ("Payroll is a €650K tailwind.", ("pay_d",)),
    ("A positive variance of €410K in EBITDA.", ("eb_d",)),
    ("EBITDA took off €300K of revenue.", ("rev_d",)),
]


@pytest.mark.parametrize("text, ids", WRONG_DIRECTION)
def test_a_direction_word_that_contradicts_the_change_is_refused(text, ids):
    assert "direction" in codes(text, *ids), text


def test_a_change_claimed_for_an_amount_with_no_change_cited_is_refused():
    assert codes("ARR grows to €35,700K.", "arr") == ["direction"]


def test_a_negated_direction_is_refused():
    assert codes("EBITDA is not €410K higher.", "eb_d") == ["negation"]


@pytest.mark.parametrize(
    "text, ids",
    [
        ("Revenue is €36,500K.", ("rev",)),  # a number that was never computed
        ("Revenue is €36.2M.", ("rev",)),  # the same amount in another rounding
        ("Revenue is €36,200.", ("rev",)),
        ("EBITDA is €410K lower, 9% down.", ("eb_d",)),
        ("EBITDA is €410K lower.", ("rev_d",)),  # right figure, but not of the facts it cites
        ("Revenue is €300k higher.", ("rev_d",)),
        ("Revenue is 0.8 percent higher.", ("rev_d",)),
        ("Headcount is 42.", ("rev",)),
        ("Revenue is €36,200K, €1,000K of it from 3 deals.", ("rev",)),
    ],
)
def test_a_figure_that_is_not_in_the_cited_facts_is_refused(text, ids):
    assert "unknown_number" in codes(text, *ids), text


@pytest.mark.parametrize("text", ["Cash is lowest in Mar 27.", "Revenue grows in FY28.", "Costs fall in Q3.", "By October 2028 it ends."])
def test_a_period_that_was_not_given_is_refused(text):
    assert "unknown_period" in codes(text, "cash_low", "rev_d")


@pytest.mark.parametrize("text", ["Revenue doubled.", "Two lines drive it.", "Costs are half a million higher."])
def test_a_quantity_in_words_is_refused(text):
    assert "spelled_number" in codes(text, "rev_d", "pay_d")


def test_one_euro_style_in_a_sentence():
    facts = [FACTS["rev_d"], Fact("m", "revenue", ("€36.2M",), ("revenue",))]
    assert {p.code for p in check_text("Revenue is €36.2M, €300K higher.", facts)} == {"mixed_style"}
    assert check_text("Revenue is €36.2M. It is €300K higher.", facts) == []


def test_an_unknown_fact_id_is_refused_and_every_item_is_checked():
    items = [("Revenue is €300K higher.", ["rev_d"]), ("EBITDA is €410K higher.", ["eb_d", "nonsense"])]
    assert sorted(p.code for p in check(items, FACTS, PERIODS)) == ["direction", "unknown_fact"]


def test_the_message_names_the_word_and_the_figure():
    problem = check_text("EBITDA is €410K higher.", [FACTS["eb_d"]])[0]
    assert '"higher"' in problem.message and "€410K" in problem.message
