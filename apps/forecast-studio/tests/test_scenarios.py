"""Milestone 4.5, the Scenarios page: FS-32 (the presets), FS-34 (the compare table and covenant status) and FS-35 (the bridge).

The rules are checked by hand without a database. The database tests go through the API and compare with /calculate, /pl and with the
`rpt` views Power BI reads.
"""

from __future__ import annotations

import math
import random
from datetime import date
from itertools import permutations

import pytest
from test_drivers_page import calc, scenario
from test_engine import drivers as fixture_drivers
from test_engine_golden import fixture_history
from test_sessions import fake_turnstile, tidy  # noqa: F401  (fixtures)
from test_view_api import adjustment, session  # noqa: F401  (fixture)

from app import context, scenarios
from app.schemas import CustomScenario
from app.series import fiscal_year_end_year
from engine import apply_preset, calculate, calculate_all
from engine.kpis import CovenantTest, covenant_tests
from engine.state import CovenantSettings

API = "/api/forecast"
WINDOW = [date(2026, 12, 31), *[date(2027, m, 28) for m in range(1, 12)]]  # Dec 26 to Nov 27


# ----------------------------------------------------------------------------- FS-32: the presets of section 5.5


@pytest.mark.parametrize(
    ("sid", "nb", "churn", "expansion", "fx_end"),
    [("up", 1.15, 0.85, 1.10, None), ("down", 0.70, 1.60, 0.80, 1.20)],
)
def test_the_presets_apply_the_multipliers_of_section_5_5(sid, nb, churn, expansion, fx_end):
    base = fixture_drivers()
    made = apply_preset(base, sid)
    for before, after in zip(base.regions, made.regions, strict=True):
        assert after.nb == pytest.approx(before.nb * nb)
        assert after.monthly == pytest.approx([v * nb for v in before.monthly])
        assert after.pipe.created == pytest.approx([v * nb for v in before.pipe.created])
        assert after.churnA == pytest.approx(before.churnA * churn)
        assert after.expA == pytest.approx(before.expA * expansion)
        assert after.contrA == before.contrA  # contraction has no multiplier
    assert made.fx.end == (base.fx.end if fx_end is None else fx_end)
    assert made.fx.start == base.fx.start
    assert made.costs == base.costs and made.people == base.people and made.capex == base.capex


def test_base_has_no_multiplier_and_every_scenario_gets_the_adjustments():
    history, settings = fixture_history()
    base = fixture_drivers()
    assert apply_preset(base, "base") == base
    results = calculate_all(history, base, [], settings)
    from engine import Adjustment

    extra = [Adjustment(id=1, acc="6040", months=[2], type="increase", amount=1000, comment="c")]
    adjusted = calculate_all(history, base, extra, settings)
    for sid in ("base", "up", "down"):
        assert adjusted[sid].pl["6040"][2] == pytest.approx(results[sid].pl["6040"][2] + 1000)


def test_the_card_says_what_makes_the_scenario():
    history, settings = fixture_history()
    base = fixture_drivers()
    results = calculate_all(history, base, [], settings, {"up": base})
    cards = {c.id: c for c in scenarios.cards(results, ["base", "up", "down"], base, base, {"up": base}, date(2027, 11, 30))}
    assert cards["base"].changes == ["Default drivers: the last 12 months"]
    assert not cards["base"].follows and not cards["base"].ownDrivers
    assert cards["up"].changes == ["Its own drivers"] and cards["up"].ownDrivers and not cards["up"].follows
    assert cards["down"].changes == ["New business × 0.70", "Churn × 1.60", "Expansion × 0.80", "EUR/USD 1.20 by Nov 27"]
    assert cards["down"].follows
    typed = base.model_copy(deep=True)
    typed.regions[0].nb += 1000
    changed = scenarios.cards(results, ["base"], typed, base, {}, date(2027, 11, 30))
    assert changed[0].changes == ["Your drivers"]


def test_a_scenario_of_its_own_cannot_take_the_name_of_a_column():
    for name in ("budget", "published", "none", "base"):
        with pytest.raises(ValueError):
            CustomScenario(id=name, name="x", drivers=fixture_drivers())


# ----------------------------------------------------------------------------- covenants: Home's tests, and the tightest one


def covenant(m: int, *, ltm=4.0e6, floor=3.35e6, cash=20e6, liquidity=5e6, leverage=-4.0, maximum=3.0) -> CovenantTest:
    return CovenantTest(
        test_date=date(2027, m, 28),
        month=m,
        ltm_ebitda=ltm,
        min_ltm_ebitda=floor,
        ltm_ok=floor is None or ltm >= floor,
        min_cash=cash,
        min_liquidity=liquidity,
        liquidity_ok=cash >= liquidity,
        net_leverage=leverage,
        max_net_leverage=maximum,
        leverage_ok=leverage is None or leverage <= maximum,
    )


def test_the_tightest_test_is_the_one_with_the_least_room_as_a_share_of_its_limit():
    status = scenarios.covenant_status([covenant(3, ltm=4.0e6), covenant(6, ltm=3.45e6, cash=6e6)])
    assert status.status == "pass" and status.firstBreach is None
    # EBITDA has 3.0% to spare, liquidity 20%, leverage more than 200%
    assert status.tightestTest == "Minimum EBITDA, Jun 27"
    assert status.tightestDetail == "€3.45M against a minimum of €3.35M: 3.0% to spare"
    liquidity = scenarios.covenant_status([covenant(3, ltm=5e6, cash=5.2e6)])
    assert liquidity.tightestTest == "Minimum liquidity, Mar 27"
    assert liquidity.tightestDetail == "€5.20M against a minimum of €5.00M: 4.0% to spare"


def test_a_breach_names_the_first_failed_test_like_home_and_the_worst_one_as_tightest():
    status = scenarios.covenant_status([covenant(3), covenant(6, ltm=3.2e6), covenant(9, ltm=2.9e6)])
    assert status.status == "breach" and status.firstBreach == "Jun 27"
    assert status.tightestTest == "Minimum EBITDA, Sep 27"
    assert status.tightestDetail == "€2.90M against a minimum of €3.35M: 13.4% short"


def test_two_amounts_that_would_print_the_same_are_written_in_thousands():
    status = scenarios.covenant_status([covenant(9, ltm=3.348e6)])
    assert status.status == "breach"
    assert status.tightestDetail == "€3,348K against a minimum of €3,350K: 0.1% short"


def test_net_debt_with_no_ebitda_is_a_breach_of_leverage():
    test = covenant(3, ltm=-1.0, floor=None, cash=6e6, leverage=None)
    test.leverage_ok = False
    status = scenarios.covenant_status([test])
    assert status.status == "breach" and status.tightestTest == "Net leverage, Mar 27"


def test_no_test_gives_no_status():
    assert scenarios.covenant_status([]).status == "none"


def test_a_version_that_stops_early_is_only_tested_on_whole_quarters():
    cov = CovenantSettings({}, 3.0e6, 5e6, 3.0)
    history = [300_000.0] * 12
    months: list = [300_000.0] * 10 + [None, None]  # to Sep 27, as the Budget
    cash: list = [20e6] * 10 + [None, None]
    tests = covenant_tests(WINDOW, history, months, cash, cov)
    assert [t.test_date.month for t in tests] == [12, 3, 6, 9]  # the window's four quarter ends are all covered
    short = covenant_tests(WINDOW, history, [300_000.0] * 5 + [None] * 7, [20e6] * 5 + [None] * 7, cov)
    assert [t.test_date.month for t in short] == [12, 3]


# ----------------------------------------------------------------------------- FS-35: the bridge


def test_whole_euros_always_add_up_and_no_step_moves_by_a_euro():
    rng = random.Random(45)
    for _ in range(3000):
        start, steps = rng.uniform(-5e6, 5e6), [rng.uniform(-2e6, 2e6) for _ in range(8)]
        if rng.random() < 0.3:
            steps = [0.0 if rng.random() < 0.5 else round(v) + 0.5 for v in steps]  # halves and exact zeros
        total = scenarios.round_half_up(start + sum(steps)) - scenarios.round_half_up(start)
        rounded = scenarios.round_to_total(steps, total)
        assert sum(rounded) == total
        for value, whole in zip(steps, rounded, strict=True):
            assert abs(value - whole) < 1 + 1e-6
            if value == 0.0:
                assert whole == 0


def sources(drivers=None):
    history, settings = fixture_history()
    results = calculate_all(history, drivers or fixture_drivers(), [], settings)
    return history, [scenarios.scenario_source(r) for r in results.values()], results


def test_the_bridge_holds_every_account_once():
    history, _, _ = sources()
    parts = scenarios._bridge_parts(history.dims)
    codes = [c for p in parts for c in p[3]]
    assert sorted(codes) == sorted(a.code for a in history.dims.accounts) and len(codes) == len(set(codes))
    assert [p[1] for p in parts] == [
        "Subscription", "Usage and overage", "Professional services", "Payroll",
        "Non-payroll COGS", "Non-payroll S&M", "Non-payroll R&D", "Non-payroll G&A",
    ]  # fmt: skip


def test_the_bridge_goes_from_one_ebitda_to_the_other():
    history, (base, up, down), results = sources()
    out = scenarios.bridge(base, down, history.dims, history.months)
    assert out.fromValue == scenarios.round_half_up(results["base"].kpis.ebitda)
    assert out.toValue == scenarios.round_half_up(results["down"].kpis.ebitda)
    assert out.fromValue + sum(s.amount for s in out.steps) == out.toValue
    assert out.months == list(range(12))


def test_the_bridge_uses_only_the_months_both_sides_have_and_says_so():
    history, (base, up, _), _ = sources()
    short = scenarios.Source(
        **{**up.__dict__, "id": "budget", "name": "Budget", "pl": {c: v[:10] + [None, None] for c, v in up.pl.items()}}
    )
    out = scenarios.bridge(base, short, history.dims, history.months)
    assert out.months == list(range(10))
    assert out.sentence.startswith(f"Over {out.monthsLabel}, the months both have: ")
    assert out.fromValue + sum(s.amount for s in out.steps) == out.toValue


def test_there_is_no_bridge_without_two_sides_and_a_common_month():
    history, (base, up, _), _ = sources()
    same = scenarios.bridge(base, base, history.dims, history.months)
    assert same.steps == [] and same.fromValue is None and same.sentence == "Pick two different versions to compare."
    nothing = scenarios.Source(**{**up.__dict__, "name": "Budget", "pl": {c: [None] * 12 for c in up.pl}})
    out = scenarios.bridge(base, nothing, history.dims, history.months)
    assert out.steps == [] and "no forecast month in common" in out.sentence


def test_the_sentence_is_in_thousands_and_names_the_two_biggest_drivers():
    steps = [("subscription revenue", -1_900_000.0), ("payroll", 250_400.0), ("usage and overage revenue", -100.0)]
    assert scenarios.bridge_sentence("Base", "Downside", -1_649_700, steps) == (
        "Downside EBITDA is €1,650K lower than Base. The biggest driver is subscription revenue (takes away €1,900K), "
        "then payroll (adds €250K)."
    )
    assert scenarios.bridge_sentence("Base", "Upside", 200_000, [("payroll", 200_000.0)]) == (
        "Upside EBITDA is €200K higher than Base. The only driver is payroll (adds €200K)."
    )
    assert "within €1K" in scenarios.bridge_sentence("A", "B", 100, [("payroll", 100.0)])
    assert scenarios.bridge_sentence("A", "B", 0, [("payroll", 0.0)]) == "B and A have the same EBITDA, line by line."


# ----------------------------------------------------------------------------- through the API, on the database


def page(c, headers, **body) -> dict:
    r = c.post(f"{API}/scenarios", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def view(answer: dict, view_id: str = "next12") -> dict:
    return next(v for v in answer["views"] if v["id"] == view_id)


def answer_view(answer: dict) -> dict:
    """The table that has every column (the Budget too): the fiscal-year one when the Budget is a fiscal year."""
    return answer["views"][-1]


def column(v: dict, column_id: str) -> dict:
    """One column of the table as row id -> value, plus its name, months and covenant."""
    i = next(i for i, col in enumerate(v["columns"]) if col["id"] == column_id)
    return {"values": {r["id"]: r["values"][i] for r in v["rows"]}, "notes": {r["id"]: r["notes"][i] for r in v["rows"]}, **v["columns"][i]}


@pytest.mark.db
def test_the_page_needs_a_session_and_known_sides(session):  # noqa: F811
    c, headers, _ = session
    assert c.post(f"{API}/scenarios", json={}).status_code == 401
    r = c.post(f"{API}/scenarios", json={"fromId": "nothing"}, headers=headers)
    assert r.status_code == 422 and "nothing" in r.json()["message"]


@pytest.mark.db
def test_opening_the_page_saves_no_draft(session):  # noqa: F811
    c, headers, _ = session
    page(c, headers)
    assert c.get(f"{API}/drafts/current", headers=headers).json()["exists"] is False


@pytest.mark.db
def test_every_scenario_column_and_card_equals_calculate_and_the_pl(session):  # noqa: F811
    """With an adjustment and an Upside of its own, so the comparison is not only about the defaults."""
    c, headers, _ = session
    own = context.get().defaults.model_copy(deep=True)
    own.regions[0].nb *= 2
    body = {"adjustments": [adjustment()], "overrides": {"up": own.model_dump(mode="json")}}
    answer = page(c, headers, **body)
    table = view(answer)
    assert answer["adjustmentCount"] == 1
    for sid in ("base", "up", "down"):
        home = calc(c, headers, selected=sid, **body)
        k = scenario(home, sid)["kpis"]
        col, card = column(table, sid), next(x for x in answer["cards"] if x["id"] == sid)
        v = col["values"]
        for row, kpi in (
            ("revenue", "revenue"), ("ebitda", "ebitda"), ("ebitdaMargin", "ebitdaMargin"), ("grossMargin", "grossMargin"),
            ("arr", "arrEnd"), ("headcount", "headcountEnd"), ("lowestCash", "lowestCash"), ("cash", "cashEnd"), ("fcf", "fcf"),
        ):  # fmt: skip
            assert v[row] == pytest.approx(k[kpi]), (sid, row)
        assert card["revenue"] == pytest.approx(k["revenue"]) and card["ebitda"] == pytest.approx(k["ebitda"])
        assert card["lowestCash"] == pytest.approx(k["lowestCash"]) and card["lowestCashMonth"] == k["lowestCashMonth"]
        assert v["interest"] == pytest.approx(sum(home["detail"]["cash"]["interest"]))
        assert v["fcfWithInterest"] == pytest.approx(sum(home["detail"]["cash"]["netCashFlow"]))

        pl = c.post(f"{API}/pl", json={**body, "selected": sid, "view": "fn", "compare": "none"}, headers=headers).json()
        rows = {r["id"]: sum(r["forecast"]) for r in pl["rows"] if r["kind"] == "amount"}
        assert v["revenue"] == pytest.approx(rows["rev"]) and v["ebitda"] == pytest.approx(rows["eb"])
        by_account = {r["account"]: sum(r["forecast"]) for r in pl["rows"] if r["account"]}
        dims = context.get().history.dims
        for fn in ("COGS", "S&M", "R&D", "G&A"):
            assert v[f"fn-{fn}"] == pytest.approx(sum(by_account[a.code] for a in dims.accounts if a.function == fn and a.kind != "rev"))
        assert v["payroll"] == pytest.approx(sum(by_account[a.code] for a in dims.accounts if a.kind == "pay"))
        assert v["nonPayroll"] == pytest.approx(sum(by_account[a.code] for a in dims.accounts if a.kind == "np"))
        assert v["payroll"] + v["nonPayroll"] == pytest.approx(v["totalCosts"])
        assert sum(v[f"fn-{fn}"] for fn in ("COGS", "S&M", "R&D", "G&A")) == pytest.approx(v["totalCosts"])
        assert v["revenue"] - v["totalCosts"] == pytest.approx(v["ebitda"])

        # the covenant status is the one Home's red note is about
        tests = scenario(home, sid)["covenants"]
        broken = [t for t in tests if not t["ok"]]
        assert col["covenant"]["status"] == ("breach" if broken else "pass")
        notes = [a for a in home["attention"] if a["id"] == f"cov-{sid}"]
        assert bool(notes) == bool(broken)
        if broken:
            assert col["covenant"]["firstBreach"] in notes[0]["text"]
        assert col["covenant"]["tightestTest"] and col["covenant"]["tightestDetail"]


@pytest.mark.db
def test_budget_and_last_published_equal_what_power_bi_reads(session, monkeypatch):  # noqa: F811
    from app import db

    monkeypatch.setattr(scenarios, "build_leads", lambda *a: False)  # the database holds the forecast months; the leads have their own test
    c, headers, _ = session
    ctx = context.get()
    answer = page(c, headers)
    # the 12-month table has no Budget column when the Budget is one fiscal year (4.11c); the fiscal-year table has every column
    twelve = [col["id"] for col in view(answer)["columns"]]
    assert twelve in (["base", "up", "down", "budget", "published"], ["base", "up", "down", "published"])
    assert [col["id"] for col in answer["views"][-1]["columns"]] == ["base", "up", "down", "budget", "published"]
    keys = {"budget": 2, "published": ctx.series.last_published.scenario_key}
    months = [int(m.strftime("%Y%m%d")) for m in ctx.history.months]
    with db.connection() as conn:
        cur = conn.cursor()
        for table in answer["views"]:
            for cid, key in keys.items():
                if cid not in [x["id"] for x in table["columns"]]:
                    continue
                col = column(table, cid)
                assert col["months"], f"{cid} has no month in {table['id']}"
                picked = [months[m] for m in col["months"]]
                marks = ",".join("?" * len(picked))
                v = col["values"]
                pl = {
                    (r[0], r[1], r[2]): float(r[3])
                    for r in cur.execute(
                        "SELECT x.AccountCode, x.AccountGroup, x.CostType, SUM(f.Amount) FROM [rpt].[Financials] f "
                        "JOIN [rpt].[Account] x ON x.AccountKey = f.AccountKey "
                        f"WHERE f.ScenarioKey = ? AND f.DateKey IN ({marks}) GROUP BY x.AccountCode, x.AccountGroup, x.CostType",
                        key,
                        *picked,
                    ).fetchall()
                }
                revenue = sum(a for (_, group, _), a in pl.items() if group == "Revenue")
                costs = sum(a for (_, group, _), a in pl.items() if group != "Revenue")
                assert v["revenue"] == pytest.approx(revenue) and v["totalCosts"] == pytest.approx(costs)
                assert v["ebitda"] == pytest.approx(revenue - costs)
                for account in ctx.history.dims.accounts:
                    if account.kind == "rev":
                        stored = sum(a for (code, _, _), a in pl.items() if code == account.code)
                        assert v[f"rev-{account.code}"] == pytest.approx(stored)
                last = picked[-1]

                def one(sql, date_key, scenario_key=key):
                    return float(cur.execute(sql, scenario_key, date_key).fetchone()[0])

                assert v["arr"] == pytest.approx(
                    one("SELECT SUM(ClosingARR) FROM [rpt].[RecurringRevenue] WHERE ScenarioKey = ? AND DateKey = ?", last)
                )
                assert v["headcount"] == pytest.approx(
                    one("SELECT SUM(Headcount) FROM [rpt].[Headcount] WHERE ScenarioKey = ? AND DateKey = ?", last)
                )
                assert v["cash"] == pytest.approx(
                    one("SELECT ClosingCash FROM [rpt].[CashFlow] WHERE ScenarioKey = ? AND DateKey = ?", last)
                )
                flows = cur.execute(
                    "SELECT SUM(FreeCashFlow), SUM(InterestIncome), MIN(ClosingCash) FROM [rpt].[CashFlow] "
                    f"WHERE ScenarioKey = ? AND DateKey IN ({marks})",
                    key,
                    *picked,
                ).fetchone()
                assert v["fcfWithInterest"] == pytest.approx(float(flows[0]))
                assert v["interest"] == pytest.approx(float(flows[1]))
                assert v["fcf"] == pytest.approx(float(flows[0]) - float(flows[1]))
                assert v["lowestCash"] == pytest.approx(float(flows[2]))
                assert col["covenant"]["status"] in ("pass", "breach")


@pytest.mark.db
def test_same_months_for_all_covers_the_budget_months_in_every_column(session):  # noqa: F811
    c, headers, _ = session
    ctx = context.get()
    covered = scenarios.budget_source(ctx.series, ctx.history.months).covered(ctx.history.dims)
    answer = page(c, headers)
    if len(covered) == 12:
        pytest.skip("the Budget covers the whole window here")
    full, same = view(answer), view(answer, "budgetMonths")
    # 4.11c: never a mixed table: the 12-month view has no Budget column (and says why), the fiscal-year view has it over its own months
    assert "budget" not in [col["id"] for col in full["columns"]] and "fiscal year" in full["note"]
    # 4.11d: the fiscal year is the whole year: the actual months before the window plus the forecast months, the same total as the P&L
    n_actual = sum(1 for d in ctx.actuals.hist_months if fiscal_year_end_year(d) == fiscal_year_end_year(ctx.history.months[0]))
    assert same["label"].startswith("Fiscal year FY") and f"{n_actual} actual + {len(covered)} forecast months" in same["label"]
    assert same["note"] is not None and "actual in every column except" in same["note"]
    budget = column(same, "budget")
    assert budget["months"] == covered and budget["note"] is None
    assert all(col["months"] == covered and col["note"] is None for col in same["columns"])
    base_home = calc(c, headers)
    rev = ctx.history.dims.revenue_accounts
    lead_revenue = sum(
        ctx.actuals.pl[a][i]
        for a in rev
        for i, d in enumerate(ctx.actuals.hist_months)
        if fiscal_year_end_year(d) == fiscal_year_end_year(ctx.history.months[0])
    )
    assert column(same, "base")["values"]["revenue"] == pytest.approx(
        lead_revenue + sum(scenario(base_home, "base")["series"]["revenue"][m] for m in covered)
    )
    pl = c.post("/api/forecast/pl", json={}, headers=headers).json()  # against the Budget: the same fiscal year
    revenue_row = next(r for r in pl["rows"] if r["id"] == "rev")
    assert column(same, "base")["values"]["revenue"] == pytest.approx(sum(revenue_row["actual"]) + sum(revenue_row["forecast"]))
    assert budget["values"]["revenue"] == pytest.approx(sum(revenue_row["compareActual"]) + sum(revenue_row["compare"]))


@pytest.mark.db
def test_the_bridge_closes_to_the_euro_between_any_two(session, monkeypatch):  # noqa: F811
    monkeypatch.setattr(scenarios, "build_leads", lambda *a: False)  # the bridge counts forecast months only, like the table here
    c, headers, _ = session
    body = {"adjustments": [adjustment()]}
    first = page(c, headers, **body)
    ids = [o["id"] for o in first["options"]]
    assert ids == ["base", "up", "down", "budget", "published"]
    # the pairs are built from the same code the route calls, so the loop does not use up the visitor's rate limit
    from app.scenarios_api import build
    from app.schemas import ScenariosRequest

    ctx = context.get()
    for source, target in permutations(ids, 2):
        out = build(ctx, ScenariosRequest(fromId=source, toId=target, **body))
        b = out.bridge
        assert b.fromValue + sum(s.amount for s in b.steps) == b.toValue, (source, target)
        assert len(b.steps) == 8 and b.sentence
        table = view(out.model_dump(mode="json"), "budgetMonths" if len(b.months) < 12 else "next12")
        assert column(table, source)["months"] == b.months and column(table, target)["months"] == b.months
        assert math.floor(column(table, source)["values"]["ebitda"] + 0.5) == b.fromValue
        assert math.floor(column(table, target)["values"]["ebitda"] + 0.5) == b.toValue
    reverse = build(ctx, ScenariosRequest(fromId="down", toId="base", **body)).bridge
    forward = build(ctx, ScenariosRequest(fromId="base", toId="down", **body)).bridge
    assert reverse.fromValue == forward.toValue and reverse.toValue == forward.fromValue
    assert page(c, headers, fromId="base", toId="budget")["bridge"]["steps"]


@pytest.mark.db
def test_an_adjustment_is_in_every_scenario_and_not_in_the_budget(session):  # noqa: F811
    c, headers, _ = session
    without, with_one = page(c, headers), page(c, headers, adjustments=[adjustment()])
    for sid in ("base", "up", "down"):
        assert column(view(with_one), sid)["values"]["ebitda"] > column(view(without), sid)["values"]["ebitda"]
    for sid in ("budget", "published"):
        before, after = answer_view(without), answer_view(with_one)
        assert column(after, sid)["values"] == column(before, sid)["values"]


def test_one_scenario_matches_the_same_calculation_alone():
    history, (base, _, _), results = sources()
    alone = calculate(history, fixture_drivers(), [], fixture_history()[1])
    assert base.cash == pytest.approx(alone.cash.close) and results["base"].kpis.ebitda == pytest.approx(alone.kpis.ebitda)
