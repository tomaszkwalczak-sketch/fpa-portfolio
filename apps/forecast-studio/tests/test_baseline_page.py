"""The Baseline page's server side (milestone 4.2b, FS-14 to FS-16; 4.10e2): the sentences, method choices and the comparison of a series
with its drivers.

The unit tests use numbers worked out by hand. The `db` tests write a run with known numbers into the local FinanceHub (as
test_baseline_api.py does) and remove exactly that run afterwards.
"""

from __future__ import annotations

from datetime import date

import pytest
from test_attention import base_drivers, inputs
from test_baseline_api import MONTHS, Level, row, rows_for, stored_run  # noqa: F401  (fixture)
from test_sessions import client, fake_ip, fake_turnstile, tidy  # noqa: F401  (fixtures)
from test_view_api import session  # noqa: F401  (fixture)

from app import attention, baseline, compare
from app.baseline_api import benchmark_text, fmt, headline, lumpy_sentence, sentence

API = "/api/forecast"


# ----------------------------------------------------------------------------- the comparison of a series with its drivers, by hand


def test_the_verdict_by_hand():
    # statistics 1,000 with a range of 900 to 1,100 (the gap is the drivers against the statistics)
    assert compare.verdict(0.0, 1000.0, 900.0, 1100.0) == "agree"
    assert compare.verdict(2.9, 1029.0, 900.0, 1100.0) == "agree"  # within the 3% of the Needs-attention rule
    assert compare.verdict(3.0, 1030.0, 900.0, 1100.0) == "agree"  # exactly on the limit still agrees, as the rule does
    # inside the 3% but outside a narrow range: the words follow the range, so it is plausible, not "agree" (4.11b)
    assert compare.verdict(1.9, 1019.0, 1000.0, 1010.0) == "plausible"
    assert compare.verdict(-1.9, 981.0, 990.0, 1000.0) == "plausible"
    assert compare.verdict(8.0, 1080.0, 900.0, 1100.0) == "plausible"  # further than 3% but inside the range
    assert compare.verdict(-8.0, 920.0, 900.0, 1100.0) == "plausible"
    assert compare.verdict(15.0, 1150.0, 900.0, 1100.0) == "high"
    assert compare.verdict(-15.0, 850.0, 900.0, 1100.0) == "low"


def test_the_conclusion_is_said_plainly():
    assert headline("agree", 1.2) == "Your drivers and statistics agree."
    assert headline("plausible", 8.04) == "Your drivers are plausible: 8.0% above statistics, inside the statistical range."
    assert headline("plausible", -8.04) == "Your drivers are plausible: 8.0% below statistics, inside the statistical range."
    assert headline("plausible", 1.95, inside_range=False) == (
        "Your drivers are plausible: 1.9% above statistics, just above the statistical range but within the 3% line."
    )
    assert headline("plausible", -1.95, inside_range=False) == (
        "Your drivers are plausible: 1.9% below statistics, just below the statistical range but within the 3% line."
    )
    assert headline("high", 15.0) == "Your drivers look high: 15.0% above statistics, and above the statistical range."
    assert headline("low", -15.0) == "Your drivers look low: 15.0% below statistics, and below the statistical range."


def test_a_straight_driver_is_solved_exactly_from_two_runs():
    # a cost of 2,000 a month at a rate of 5 is 12 x 2,000 x 5/100 = 1,200 a year, plus a one-off of 100 that does not depend on the rate
    def total(rate: float) -> float:
        return 12 * 2000 * rate / 100 + 100

    s = compare._straight(total, 0.0, 1e9, 5.0, 1000.0)  # to reach 1,000 the rate is (1,000 - 100) / 240 = 3.75
    assert s.value == pytest.approx(3.75) and s.stays == ""
    below = compare._straight(total, 0.0, 1e9, 5.0, 50.0)  # even at a rate of 0 the one-off alone is 100, above 50
    assert below.value is None and below.stays == "above" and below.best == pytest.approx(100.0) and below.at == 0.0
    assert compare._straight(lambda v: 700.0, 0.0, 1e9, 5.0, 900.0) is None  # the driver does not move this series
    capped = compare._straight(total, 0.0, 10.0, 5.0, 5000.0)  # the field stops at 10: 12 x 2,000 x 10/100 + 100 = 2,500
    assert capped.value is None and capped.stays == "below" and capped.best == pytest.approx(2500.0) and capped.at == 10.0


def test_churn_is_found_by_halving_and_a_gap_it_cannot_close_is_named():
    def total(churn: float) -> float:  # falls as churn rises, and not as a straight line
        return 1000.0 * 0.99 ** (churn / 10)

    s = compare._bisect(total, 0.0, 200.0, 900.0)
    assert total(s.value) == pytest.approx(900.0, abs=1.0)
    assert compare._bisect(total, 0.0, 200.0, 1200.0).stays == "below"  # even with no churn the drivers stay below 1,200
    above = compare._bisect(total, 0.0, 200.0, 100.0)
    assert above.stays == "above" and above.at == 200.0 and above.best == pytest.approx(total(200.0))


def test_the_alignment_note_of_an_old_draft_does_not_count_as_a_comment_on_an_unusual_rate():
    drivers = base_drivers()
    drivers.regions[0].churnA *= 2
    drivers.regions[0].note = "Aligned to statistics: new business x 0.50."  # written by the button that no longer exists
    history = inputs().dims
    assert [i.id for i in attention.unusual_drivers(drivers, base_drivers(), history)] == ["drv-0-churnA"]
    drivers.regions[0].note = "Price change announced. " + drivers.regions[0].note
    assert attention.unusual_drivers(drivers, base_drivers(), history) == []


# ----------------------------------------------------------------------------- the words


def test_the_benchmark_comparison_reads_both_ways():
    assert benchmark_text(0.38) == "62% smaller error"
    assert benchmark_text(2.14) == "114% larger error"
    assert benchmark_text(1.0) == "same error"
    assert benchmark_text(None) == "no comparison"


def method_row(**kw):
    data = baseline.build("b", [row("4010:EMEA", "Theta", 1, 110.0, **kw)], date(2026, 11, 30), MONTHS)
    return data.series["4010:EMEA"].methods["Theta"]


def test_the_summary_sentence_quotes_the_runs_numbers():
    text = sentence("Theta", "subscription revenue in EMEA", 100.0, method_row(wape=2.1))
    assert text == (
        "Theta expects subscription revenue in EMEA to move from €100 a month today to €110 by Nov 27 (+10.0%). "
        "80% chance it lands between €100 and €120. In the 6-month test it missed reality by 2.1% on average, "
        "a 50% smaller error than repeating the last actual month (the Naive benchmark)."
    )
    assert "approximate 80% range" in sentence("Ensemble", "x", 0.0, method_row())
    assert "(+" not in sentence("Theta", "x", 0.0, method_row())  # no percent change from zero
    narrow = baseline.build("b", [row("4010:EMEA", "Theta", 1, 1_120_000.0, band=12_000.0)], date(2026, 11, 30), MONTHS)
    text = sentence("Theta", "x", 1.0, narrow.series["4010:EMEA"].methods["Theta"])
    assert "between €1.11M and €1.13M" in text  # one style: not "€1,108K and €1,132K" next to "€1.1M"
    tight = baseline.build("b", [row("4010:EMEA", "Theta", 1, 1_120_000.0, band=2_000.0)], date(2026, 11, 30), MONTHS)
    text = sentence("Theta", "x", 1.0, tight.series["4010:EMEA"].methods["Theta"])
    assert "between €1,118K and €1,122K" in text  # both ends would print €1.12M: thousands tell them apart


@pytest.mark.parametrize(
    ("value", "text"),
    [(0, "€0"), (412.4, "€412"), (973_400, "€973K"), (999_600, "€1.00M"), (1_106_000, "€1.11M"), (9_994_000, "€9.99M"),
     (33_260_000, "€33.3M"), (-1_130_000, "−€1.13M")],
)  # fmt: skip
def test_one_number_style_in_the_summary(value, text):
    assert fmt(value) == text


def lumpy_rows():
    key = "6040:LATAM"
    return (
        baseline.build(
            "b",
            [row(key, "Theta", 0, 200_000.0, wape=95.0, band=10_000.0), row(key, "SeasonalNaive", 1, 100_000.0, wape=89.9, band=10_000.0)],
            date(2026, 11, 30),
            MONTHS,
        )
        .series[key]
        .methods
    )


def test_a_lumpy_series_gets_the_last_years_average_and_the_next_years_total():
    methods = lumpy_rows()
    best, theta = methods["SeasonalNaive"], methods["Theta"]
    text = lumpy_sentence("marketing programs in LATAM", [9_000.0] * 12, best, best)
    assert text == (
        "Marketing programs in LATAM averaged €9K a month over the last 12 months (€108K in total). "
        "The most accurate method (Same as last year) expects €1.20M in total over the next 12 months (€100K a month); "
        "single months range from €90K to €110K (80% range). "
        "In the 6-month test the most accurate method missed reality by 89.9% on average, "
        "a 50% smaller error than repeating the last actual month "
        "(the Naive benchmark)."
    )
    assert "Your draft" not in text  # the draft uses the most accurate method: no extra clause
    other = lumpy_sentence("marketing programs in LATAM", [9_000.0] * 12, best, theta)
    assert other == text.replace("(80% range). ", "(80% range). Your draft uses Theta: €2.40M in total. ")
    assert "move from" not in text  # no single-month "today" figure for a lumpy series


@pytest.mark.db
def test_a_lumpy_series_on_the_page_quotes_its_own_history_and_names_the_draft_method(session, stored_run):  # noqa: F811
    c, headers, _ = session
    stored_run(Level(3.0))  # every series is then far off in the test: all are lumpy
    shown = c.get(f"{API}/baseline", headers=headers).json()["selected"]
    assert shown["lumpyNote"] is not None
    last_year = shown["history"][-12:]
    best = next(m for m in shown["methods"] if m["best"])
    other = next(m for m in shown["methods"] if not m["best"])
    assert f"averaged {fmt(sum(last_year) / 12)} a month over the last 12 months ({fmt(sum(last_year))} in total)" in best["summary"]
    assert f"The most accurate method ({best['name']}) expects {fmt(sum(best['forecast']))} in total" in best["summary"]
    assert "Your draft uses" not in best["summary"]
    assert f"Your draft uses {other['name']}: {fmt(sum(other['forecast']))} in total." in other["summary"]
    assert "move from" not in best["summary"] and "move from" not in other["summary"]


# ----------------------------------------------------------------------------- live: the routes on a run in the local database


def calc(c, headers, **body):
    return c.post(f"{API}/calculate", json=body, headers=headers).json()


@pytest.mark.db
def test_without_a_run_the_page_says_when_it_will_be_there(session):  # noqa: F811
    c, headers, _ = session
    out = c.get(f"{API}/baseline", headers=headers).json()
    assert out["available"] is False and out["message"] == "The baseline will be available after tonight's run."
    assert c.post(f"{API}/baseline/compare", json={"series": "4010:EMEA"}, headers=headers).status_code == 422
    assert c.post(f"{API}/baseline/align", json={}, headers=headers).status_code == 404  # the button and its route are gone (4.10e2)


@pytest.mark.db
def test_the_page_gets_history_test_months_and_five_methods_of_one_series(session, stored_run):  # noqa: F811
    from app import db

    c, headers, _ = session
    stored_run(Level(1.0))
    out = c.get(f"{API}/baseline", headers=headers).json()
    assert out["available"] and out["seriesCount"] == 14 and len(out["series"]) == 14
    shown = out["selected"]
    assert shown["key"] == out["series"][0]["key"] and shown["key"].startswith("4010:")
    assert len(shown["historyMonths"]) == 24 and len(shown["history"]) == 24
    assert shown["testMonths"] == shown["historyMonths"][-6:] and len(shown["months"]) == 12
    assert [m["method"] for m in shown["methods"]] == ["AutoETS", "Ensemble", "Theta", "AutoARIMA", "SeasonalNaive"]
    assert sum(m["best"] for m in shown["methods"]) == 1
    code, region = shown["key"].split(":")
    with db.connect() as conn:
        direct = (
            conn.cursor()
            .execute(
                "SELECT SUM(f.Amount) FROM [demo].[Financials] f JOIN [demo].[Account] a ON a.AccountKey = f.AccountKey "
                "JOIN [demo].[Region] r ON r.RegionKey = f.RegionKey WHERE f.ScenarioKey = 1 AND a.AccountCode = ? "
                "AND (r.Region = ? OR ? = 'All regions') "
                "AND f.DateKey = ?",
                code,
                region,
                region,
                int(shown["historyMonths"][-1].replace("-", "")),
            )
            .fetchone()[0]
        )
    assert shown["history"][-1] == pytest.approx(float(direct), abs=0.01)
    other = c.get(f"{API}/baseline", params={"series": out["series"][-1]["key"]}, headers=headers).json()
    assert other["selected"]["key"] == out["series"][-1]["key"]
    assert c.get(f"{API}/baseline", params={"series": "9999:Nowhere"}, headers=headers).status_code == 422


@pytest.mark.db
def test_a_method_choice_applies_to_that_series_and_is_saved_with_the_draft(session, stored_run):  # noqa: F811
    c, headers, _ = session
    stored_run(Level(1.0))
    page = c.get(f"{API}/baseline", headers=headers).json()["selected"]
    best = next(m for m in page["methods"] if m["best"])
    other = next(m for m in page["methods"] if not m["best"] and sum(m["forecast"]) != sum(best["forecast"]))
    methods = {page["key"]: other["method"]}
    before = compare_to(c, headers, page["key"]).json()["statistics"]
    after = compare_to(c, headers, page["key"], methods=methods).json()["statistics"]
    assert after - before == pytest.approx(sum(other["forecast"]) - sum(best["forecast"]), abs=0.1)
    assert c.put(f"{API}/drafts/current", json={"methods": methods}, headers=headers).status_code == 200
    assert c.get(f"{API}/drafts/current", headers=headers).json()["methods"] == methods
    pl = c.post(f"{API}/pl", json={"methods": methods}, headers=headers).json()
    assert pl["cells"]["rev|0"]["statistical"]["method"] == "your chosen method of each series"
    assert c.put(f"{API}/drafts/current", json={"methods": {page["key"]: "Nonsense"}}, headers=headers).status_code == 422


def compare_to(c, headers, series, **body):
    return c.post(f"{API}/baseline/compare", json={"series": series, **body}, headers=headers)


def field_of(drivers: dict, series: str):
    """The driver field behind a series, read from the drivers as the page sends them: (container, name)."""
    from app import context

    dims = context.get().history.dims
    code, region = series.split(":", 1)
    if code == "4010":
        return drivers["regions"][list(dims.regions).index(region)], "churnA"
    if code == "4020":
        return drivers, "usagePct"
    if code == "4030":
        return drivers, "psRate"
    return drivers["costs"]["acc"][code], "val"


@pytest.mark.db
def test_the_drivers_side_of_every_series_adds_up_to_the_engines_own_account_totals(session, stored_run):  # noqa: F811
    from app import context
    from engine.core import run_operations

    c, headers, _ = session
    stored_run(Level(1.0))
    ctx = context.get()
    engine = run_operations(ctx.history, ctx.defaults).pl  # the account totals the P&L is built from
    regions = [k for k in ctx.baseline.series if k.startswith("4010:")]
    assert len(regions) == len(ctx.history.dims.regions)
    out = {k: compare_to(c, headers, k).json() for k in ctx.baseline.series}
    assert all(o["scenario"] == "base" and o["scenarioName"] == "Base" for o in out.values())
    assert sum(out[k]["drivers"] for k in regions) == pytest.approx(sum(engine["4010"]), abs=1.0)  # the four regions are the account
    for key, o in out.items():
        if not key.startswith("4010:"):
            assert o["drivers"] == pytest.approx(sum(engine[key.split(":")[0]]), abs=1.0), key
        best = next(m for m in c.get(f"{API}/baseline", params={"series": key}, headers=headers).json()["selected"]["methods"] if m["best"])
        assert o["statistics"] == pytest.approx(sum(best["forecast"]), abs=1.0), key
        assert o["low"] == pytest.approx(sum(best["low"]), abs=1.0) and o["high"] == pytest.approx(sum(best["high"]), abs=1.0), key
        assert o["gapPct"] == pytest.approx((o["drivers"] - o["statistics"]) / o["statistics"] * 100, abs=1e-6), key
        assert o["verdict"] == compare.verdict(o["gapPct"], o["drivers"], o["low"], o["high"]), key
        assert o["headline"].startswith("Your drivers"), key


@pytest.mark.db
@pytest.mark.parametrize("level", [1.3, 0.7])
def test_the_driver_it_names_closes_the_gap_when_set_to_the_value_it_gives(session, stored_run, level):  # noqa: F811
    from app import context

    c, headers, _ = session
    stored_run(Level(level))
    ctx = context.get()
    default = c.get(f"{API}/drivers/default", headers=headers).json()
    closed = 0
    for key in ctx.baseline.series:
        o = compare_to(c, headers, key).json()
        if o["verdict"] == "agree":
            assert o["lever"] is None
            continue
        lever = o["lever"]
        assert lever and lever["target"]["page"] == "drivers" and lever["now"] >= 0
        holder, name = field_of(default, key)
        assert holder[name] == pytest.approx(lever["now"]), key  # it reads the field the page shows
        if lever["needed"] is None:
            assert lever["sentence"].startswith("No value of this driver closes the gap") and lever["neededText"] is None, key
            continue
        holder[name] = lever["needed"]
        again = compare_to(c, headers, key, drivers=default).json()
        assert abs(again["gapPct"]) < 0.01 and again["verdict"] == "agree" and again["lever"] is None, (key, again["gapPct"])
        assert lever["sentence"].startswith("For your drivers to match statistics, ") and lever["neededText"] in lever["sentence"]
        assert "of what it is now" not in lever["sentence"] and "churn in" not in lever["sentence"].lower(), key
        assert o["biasText"].startswith("In the 6-month test this method ") and "method no " not in o["biasText"], key
        if key.startswith("4010:"):
            assert lever["label"] == f"{key.split(':', 1)[1]} churn" and f"statistics, {lever['label']} would" in lever["sentence"], key
        holder[name] = lever["now"]  # back to the defaults for the next series
        closed += 1
    assert closed >= 4, "most series should have a driver that can close the gap"


@pytest.mark.db
def test_a_gap_that_no_value_of_the_field_can_close_says_so(session, stored_run):  # noqa: F811
    from app import context

    c, headers, _ = session
    stored_run(Level(5.0))  # five times what the drivers give: no churn rate gets there
    region = next(k for k in context.get().baseline.series if k.startswith("4010:"))
    o = compare_to(c, headers, region).json()
    assert o["verdict"] == "low" and o["lever"]["needed"] is None and o["lever"]["changePct"] is None
    assert o["lever"]["sentence"].startswith("No value of this driver closes the gap: even with ")
    assert o["lever"]["sentence"].endswith("still below statistics. Another driver would have to change.")


@pytest.mark.db
def test_the_series_scenario_and_adjustments_are_respected(session, stored_run):  # noqa: F811
    c, headers, _ = session
    stored_run(Level(1.0))
    base = compare_to(c, headers, "4020:All regions").json()
    assert base["adjustmentsNote"] is None
    adjustment = {"id": 1, "acc": "4020", "months": [0, 1], "type": "increase", "unit": "eur", "amount": 50_000, "comment": "Test"}
    adjusted = compare_to(c, headers, "4020:All regions", adjustments=[adjustment]).json()
    assert adjusted["drivers"] == pytest.approx(base["drivers"])  # holds the statistics against the drivers only
    assert adjusted["adjustmentsNote"].startswith("Your adjustments change this account by €100K in these 12 months. They are not included")
    region = c.get(f"{API}/context", headers=headers).json()["dims"]["regions"][0]
    up = compare_to(c, headers, f"4010:{region}", selected="up").json()
    assert up["scenarioName"] == "Upside"
    assert compare_to(c, headers, "9999:Nowhere").status_code == 422
    assert compare_to(c, headers, "4020:All regions", selected="nonsense").status_code == 422

@pytest.mark.db
def test_pl_rows_say_whether_the_baseline_forecasts_them(session):  # noqa: F811
    c, headers, _ = session
    rows = c.post(f"{API}/pl", json={}, headers=headers).json()["rows"]
    kinds = {a["code"]: a["kind"] for a in c.get(f"{API}/context", headers=headers).json()["dims"]["accounts"]}
    for r in rows:
        expected = r["id"] == "rev" or kinds.get(r["account"]) in ("rev", "np")
        assert r["hasStatistics"] is expected, r["label"]
    assert any(kinds.get(r["account"]) == "pay" and not r["hasStatistics"] for r in rows)
