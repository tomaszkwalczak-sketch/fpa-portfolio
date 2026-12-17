"""Milestone 4.6, the Cash page: FS-36 (KPIs and the derived assumptions), FS-37 (the monthly table), FS-38 (the waterfall),
FS-39 (covenants per quarter and the worst case), FS-40 (the default Downside breaches and Base does not) and the Excel sheet.

The rules are checked by hand without a database. The database tests go through the API and compare with /calculate, /pl, /scenarios
and with the `rpt` views Power BI reads.
"""

from __future__ import annotations

import io
from dataclasses import replace
from datetime import date

import pytest
from openpyxl import load_workbook
from test_drivers_page import calc, scenario
from test_engine import drivers as fixture_drivers
from test_engine_golden import fixture_history
from test_sessions import fake_turnstile, tidy  # noqa: F401  (fixtures)
from test_view_api import adjustment, session  # noqa: F401  (fixture)

from app import cash, context
from engine import calculate_all
from engine.drivers import CapexOneOff
from engine.kpis import CovenantTest, worst_case
from engine.state import EngineSettings

API = "/api/forecast"
SETTINGS = {"WorkingCapital.DsoDays": "53.0", "WorkingCapital.DpoDays": "34.5", "WorkingCapital.UpfrontShare": "0.6585"}


def results(**changes):
    history, settings = fixture_history()
    if changes:
        settings = replace(settings, covenants=replace(settings.covenants, **changes))
    return history, settings, calculate_all(history, fixture_drivers(), [], settings)


def row(view, key):
    return next(r for r in view.rows if r.id == key)


# ----------------------------------------------------------------------------- FS-36: the derived assumptions


def engine_with(collect=(0.42, 0.58), pay=(0.85, 0.15)) -> EngineSettings:
    _, settings = fixture_history()
    return replace(settings, collect=collect, pay=pay, tax_pct=0.10, interest_pct=0.024)


def test_the_tags_say_what_the_forecast_uses_and_what_the_actuals_took():
    by_id = {t.id: t for t in cash.tags(SETTINGS, engine_with())}
    assert by_id["collect"].text == "Customers pay after ~47 days (actuals 53)"
    assert "faster than the actuals" in by_id["collect"].tip and "optimistic" in by_id["collect"].tip
    assert by_id["pay"].text == "Suppliers paid after ~35 days"  # 34.5 days both ways: no gap to show
    assert "it took 35 days" in by_id["pay"].tip
    assert by_id["upfront"].text == "66% of ARR billed a year upfront"
    assert by_id["tax"].text == "Tax 10% of positive EBITDA"
    assert by_id["interest"].text == "Interest 2.4% a year on cash"


@pytest.mark.parametrize(("measured", "words"), [("40", "cautious side"), ("47.4", "as fast as the actuals")])
def test_the_words_about_the_gap_follow_the_numbers(measured, words):
    tag = cash.collection_tag({**SETTINGS, "WorkingCapital.DsoDays": measured}, engine_with())
    assert words in tag.tip and "optimistic" not in tag.tip


def test_a_supplier_gap_is_shown_on_the_tag_too():
    tags = cash.tags({**SETTINGS, "WorkingCapital.DpoDays": "41"}, engine_with())
    assert tags[1].text == "Suppliers paid after ~35 days (actuals 41)"


# ----------------------------------------------------------------------------- FS-37 and FS-38: the table and the waterfall


def test_every_month_of_the_table_adds_up():
    _, _, r = results()
    for result in r.values():
        t = {x.id: x for x in cash.rows(result)}
        for m in range(12):
            got = sum(t[k].values[m] for k in ("rc-sub", "rc-usage", "rc-ps"))
            paid = sum(t[k].values[m] for k in ("payroll", "sup-COGS", "sup-S&M", "sup-R&D", "sup-G&A", "tax", "capex"))
            assert t["received-total"].values[m] == pytest.approx(got) and t["paid-total"].values[m] == pytest.approx(paid)
            assert t["fcf"].values[m] == pytest.approx(got + paid)
            assert t["net"].values[m] == pytest.approx(t["fcf"].values[m] + t["interest"].values[m])
            assert t["closing"].values[m] == pytest.approx(t["opening"].values[m] + t["net"].values[m])
            assert t["closing"].values[m] == pytest.approx(result.cash.close[m])
            if m:
                assert t["opening"].values[m] == pytest.approx(t["closing"].values[m - 1])
        assert t["opening"].total == t["opening"].values[0] and t["closing"].total == t["closing"].values[11]
        for key in ("received-total", "paid-total", "fcf", "interest", "net"):
            assert t[key].total == pytest.approx(sum(t[key].values))
        assert t["fcf"].total == pytest.approx(result.kpis.fcf)


def test_the_waterfall_closes_to_the_euro():
    _, _, r = results()
    for result in r.values():
        w = cash.waterfall(result)
        assert w.fromValue + sum(s.amount for s in w.steps) == w.toValue
        assert abs(w.fromValue - result.cash.open[0]) <= 0.5 and abs(w.toValue - result.cash.close[11]) <= 0.5
        t = {x.id: x for x in cash.rows(result)}
        for s in w.steps:
            assert abs(s.amount - t[s.id].total) < 1, s.id
        assert [s.id for s in w.steps][:3] == ["rc-sub", "rc-usage", "rc-ps"] and w.steps[-1].id == "interest"


# ----------------------------------------------------------------------------- FS-39: the worst case and the headroom


def test_the_worst_case_takes_each_measure_from_whoever_is_worst():
    def test(ltm, low, leverage, ok_leverage=True):
        return CovenantTest(date(2027, 3, 31), 3, ltm, 3.0e6, ltm >= 3.0e6, low, 5e6, low >= 5e6, leverage, 3.0, ok_leverage)

    q = worst_case({"a": [test(4e6, 9e6, -2.0)], "b": [test(2e6, 20e6, -9.0)], "c": [test(5e6, 6e6, -1.0)]})[0]
    assert (q.ltm[0], q.liquidity[0], q.leverage[0], q.ok) == ("b", "c", "c", False)
    failed = worst_case({"a": [test(4e6, 9e6, 2.5)], "b": [test(4e6, 9e6, None, ok_leverage=False)]})[0]
    assert failed.leverage[0] == "b"  # a failed test is worse than any number that passed


@pytest.mark.parametrize("floor", [5e6, 5e9])  # a limit that passes, and one the cash cannot reach
def test_the_headroom_of_the_kpi_is_the_headroom_of_the_covenant_table(floor):
    history, settings, r = results(min_liquidity=floor)
    views = {v.id: v for v in cash.covenant_views(r, ["base", "up", "down"], history.months)}
    for sid, result in r.items():
        k = cash.kpis(result, history, settings.covenants, None)
        assert k.headroom == pytest.approx(min(result.cash.close) - floor)  # month-end cash only, no facility
        if not k.headroomTested:
            continue
        i = next(i for i, t in enumerate(result.covenants) if max(0, t.month - 2) <= k.headroomMonth <= t.month)
        cell = row(views[sid], "headroom").cells[i]
        assert cell.text == k.headroomText
        assert cell.note.startswith("in ")
        assert row(views[sid], "liquidity").cells[i].ok == (floor <= min(result.cash.close))


def test_a_lowest_month_after_the_last_test_says_so():
    history, settings, r = results()
    result = r["base"]
    # the app's window ends with two months that no quarter-end covers; here the last quarter's test is taken away
    low = replace(result, kpis=replace(result.kpis, lowest_cash_month=11), covenants=result.covenants[:-1])
    assert not cash.kpis(low, history, settings.covenants, None).headroomTested


def test_the_views_show_the_same_tests_as_home():
    history, _, r = results(flat_after=9e9, min_ltm_ebitda={})  # no scenario can reach this EBITDA
    views = cash.covenant_views(r, ["base", "up", "down"], history.months)
    assert [v.id for v in views] == ["base", "up", "down", "worst"]
    for v in views[:3]:
        assert [c.ok for c in row(v, "status").cells] == [t.ok for t in r[v.id].covenants]
        assert [c.ok for c in row(v, "ltm").cells] == [t.ltm_ok for t in r[v.id].covenants]
    worst = views[3]
    assert [c.text for c in row(worst, "status").cells] == ["Breach"] * len(r["base"].covenants)
    assert all(c.note.split(" · ")[0] in {x.name for x in r.values()} for c in row(worst, "ltm").cells)
    assert {c.text for c in row(worst, "leverage").cells} == {"net cash"}


# ----------------------------------------------------------------------------- through the API


def page(c, headers, **body) -> dict:
    r = c.post(f"{API}/cash", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def totals(answer: dict) -> dict:
    return {r["id"]: r["total"] for r in answer["rows"]}


def cells(answer: dict, view_id: str, row_id: str) -> list[dict]:
    v = next(v for v in answer["covenants"] if v["id"] == view_id)
    return next(r for r in v["rows"] if r["id"] == row_id)["cells"]


@pytest.mark.db
def test_the_page_needs_a_session_and_a_known_scenario(session):  # noqa: F811
    c, headers, _ = session
    assert c.post(f"{API}/cash", json={}).status_code == 401
    r = c.post(f"{API}/cash", json={"selected": "nothing"}, headers=headers)
    assert r.status_code == 422 and "nothing" in r.json()["message"]


@pytest.mark.db
def test_opening_the_cash_page_saves_no_draft(session):  # noqa: F811
    c, headers, _ = session
    page(c, headers)
    assert c.get(f"{API}/drafts/current", headers=headers).json()["exists"] is False


@pytest.mark.db
def test_the_page_agrees_with_home_the_pl_and_scenarios(session):  # noqa: F811
    """With a capex project, an adjustment and an Upside of its own, so the comparison is not only about the defaults."""
    c, headers, _ = session
    defaults = context.get().defaults
    base = defaults.model_copy(deep=True)
    base.capex.oneoffs = [CapexOneOff(month=1, amt=250_000, desc="Office fit-out")]
    own = base.model_copy(deep=True)
    own.regions[0].nb *= 2
    body = {"drivers": base.model_dump(mode="json"), "overrides": {"up": own.model_dump(mode="json")}, "adjustments": [adjustment()]}
    compare = c.post(f"{API}/scenarios", json=body, headers=headers).json()["views"][0]
    plain = page(c, headers)
    for sid in ("base", "up", "down"):
        answer = page(c, headers, selected=sid, **body)
        home = calc(c, headers, selected=sid, **body)
        k, mine, t = scenario(home, sid)["kpis"], answer["kpis"], totals(answer)
        for here, there in (
            ("lowest", "lowestCash"),
            ("lowestMonth", "lowestCashMonth"),
            ("end", "cashEnd"),
            ("fcf", "fcf"),
            ("ebitda", "ebitda"),
        ):
            assert mine[here] == pytest.approx(k[there]), (sid, here)
        assert mine["conversion"] == pytest.approx(k["fcfPctOfEbitda"])
        assert t["closing"] == pytest.approx(k["cashEnd"]) and t["fcf"] == pytest.approx(k["fcf"])
        closing = next(r for r in answer["rows"] if r["id"] == "closing")["values"]
        assert closing == pytest.approx(scenario(home, sid)["series"]["cash"])  # the chart's line

        pl = c.post(f"{API}/pl", json={**body, "selected": sid, "view": "fn", "compare": "none"}, headers=headers).json()
        ebitda = next(r for r in pl["rows"] if r["id"] == "eb")["forecast"]
        assert mine["ebitda"] == pytest.approx(sum(ebitda))
        assert -t["tax"] == pytest.approx(sum(max(0, v) for v in ebitda) * context.get().settings.tax_pct)

        i = next(i for i, col in enumerate(compare["columns"]) if col["id"] == sid)
        v = {r["id"]: r["values"][i] for r in compare["rows"]}
        assert mine["lowest"] == pytest.approx(v["lowestCash"]) and mine["end"] == pytest.approx(v["cash"])
        assert mine["fcf"] == pytest.approx(v["fcf"]) and t["interest"] == pytest.approx(v["interest"])
        assert t["net"] == pytest.approx(v["fcfWithInterest"])

        # the capex project is in the capex line, and the adjustment moved what is paid
        capex = next(r for r in answer["rows"] if r["id"] == "capex")["values"]
        assert capex == pytest.approx([-x for x in home["detail"]["capex"]["tot"]])
        assert home["detail"]["capex"]["one"][1] == 250_000

        # covenants: the page, Home's red note and the compare table say the same
        status = cells(answer, sid, "status")
        assert [x["ok"] for x in status] == [x["ok"] for x in scenario(home, sid)["covenants"]]
        broken = [q for q, x in zip(answer["quarters"], status, strict=True) if not x["ok"]]
        assert compare["columns"][i]["covenant"]["firstBreach"] == (broken[0] if broken else None)
        notes = [a for a in home["attention"] if a["id"] == f"cov-{sid}"]
        assert bool(notes) == bool(broken)
        if broken:
            assert broken[0] in notes[0]["text"] and notes[0]["target"] == {"page": "cash", "scenario": sid}
    changed = totals(page(c, headers, **body))
    assert changed["capex"] == pytest.approx(totals(plain)["capex"] - 250_000, rel=0.02)

    worst = cells(page(c, headers, **body), "worst", "status")
    each = [cells(page(c, headers, **body), sid, "status") for sid in ("base", "up", "down")]
    assert [x["ok"] for x in worst] == [all(v[i]["ok"] for v in each) for i in range(len(worst))]


@pytest.mark.db
def test_with_the_default_settings_downside_breaches_and_base_does_not(session):  # noqa: F811
    """FS-40."""
    c, headers, _ = session
    home = calc(c, headers)
    assert [a["id"] for a in home["attention"] if a["id"].startswith("cov-")] == ["cov-down"]
    answer = page(c, headers, selected="down")
    assert not all(x["ok"] for x in cells(answer, "down", "status"))
    assert all(x["ok"] for x in cells(answer, "base", "status"))


@pytest.mark.db
def test_last_published_and_budget_cash_are_what_power_bi_reads(session):  # noqa: F811
    from app import db

    c, headers, _ = session
    ctx = context.get()
    answer = page(c, headers)
    shown = c.get(f"{API}/context", headers=headers).json()
    months = [int(m.strftime("%Y%m%d")) for m in ctx.history.months]
    marks = ",".join("?" * 12)
    with db.connection() as conn:
        cur = conn.cursor()

        def stored(key):
            rows = cur.execute(
                "SELECT DateKey, ClosingCash, FreeCashFlow, InterestIncome FROM [rpt].[CashFlow] "
                f"WHERE ScenarioKey = ? AND DateKey IN ({marks})",
                key,
                *months,
            ).fetchall()
            return {int(r[0]): (float(r[1]), float(r[2]) - float(r[3])) for r in rows}

        published = stored(ctx.series.last_published.scenario_key)
        budget = stored(2)
        today = cur.execute(
            "SELECT ClosingCash FROM [rpt].[CashFlow] WHERE ScenarioKey = 1 AND DateKey = ?", int(ctx.history.as_of.strftime("%Y%m%d"))
        ).fetchone()[0]
    k = answer["kpis"]
    assert k["today"] == pytest.approx(float(today))
    assert k["publishedName"] == ctx.series.last_published.name
    assert k["publishedEnd"] == pytest.approx(published[months[-1]][0])
    assert k["publishedFcf"] == pytest.approx(sum(v[1] for v in published.values()))
    # the lines of the chart
    assert shown["lastPublished"]["series"]["cash"] == pytest.approx([published[m][0] for m in months])
    assert [v for v in shown["budget"]["series"]["cash"][12:] if v is not None] == pytest.approx(
        [budget[m][0] for m in months if m in budget]
    )


@pytest.mark.db
def test_the_excel_sheet_capex_and_cash_holds_the_pages_numbers(session):  # noqa: F811
    c, headers, _ = session
    answer = page(c, headers, selected="down")
    book = load_workbook(io.BytesIO(c.get(f"{API}/export/pl.xlsx?scenario=down", headers=headers).content))
    assert book.sheetnames == ["P&L", "Capex and cash", "Notes"]
    sheet = book["Capex and cash"]
    assert "Downside" in sheet["A1"].value
    lines = {r[0]: list(r[1:]) for r in sheet.iter_rows(values_only=True) if r[0]}
    for item in answer["rows"]:
        if item["kind"] == "money" and item["id"] != "capex":
            assert lines[item["label"]][:12] == pytest.approx(item["values"]), item["label"]
            assert lines[item["label"]][12] == pytest.approx(item["total"])
    capex = next(r for r in answer["rows"] if r["id"] == "capex")
    assert lines["Capex"][:12] == pytest.approx(capex["values"])
    assert lines["Total capex"][:12] == pytest.approx([-v for v in capex["values"]])
    assert lines["All three tests"][: len(answer["quarters"])] == [x["text"] for x in cells(answer, "down", "status")]
    assert lines["Headroom over minimum liquidity"][0] > 0
