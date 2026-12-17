"""Milestone 4.3a, the Drivers page (Revenue and People): FS-18, FS-20, FS-21, FS-22 and FS-26.

The engine rules are checked by hand on the golden fixture (no database). The database tests check what the page reads (departments,
open deals, the drivers of each scenario, "vs default drivers"), that a changed driver reaches the P&L, the export, the baseline gap
and the covenant rules, that a reload restores it, and that every total of the output tables reconciles.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from test_engine import drivers as fixture_drivers
from test_engine_golden import fixture_history
from test_sessions import client, fake_ip, fake_turnstile, start, tidy  # noqa: F401  (fixtures)
from test_view_api import session  # noqa: F401  (fixture)

from app import context
from app.calc_api import preset_text
from engine import Drivers, apply_preset, calculate
from engine.state import OpenDeal

TOL = 0.01


def near(a: float, b: float, tol: float = TOL) -> bool:
    return abs(a - b) <= tol


def region_new(result, region: int) -> list[float]:
    return result.operating.bridge_by_region[region]["nb"]


# ----------------------------------------------------------------------------- FS-18: the three methods, and named deals on top


def _deals():
    return (OpenDeal("A", 0, 0, 0, 100_000, 0.5), OpenDeal("B", 0, 1, 2, 200_000, 0.25), OpenDeal("C", 0, 0, 5, 900_000, 1.0))


def test_each_new_business_method_and_named_deals_on_top():
    history, settings = fixture_history()
    history = replace(history, open_deals=_deals())
    d = fixture_drivers()
    g = d.regions[0]
    d.deals = []

    runrate = calculate(history, d, [], settings)
    assert all(near(region_new(runrate, 0)[m], g.nb * d.seasNB[m]) for m in range(12))

    g.method, g.monthly = "monthly", [1_000.0 * (m + 1) for m in range(12)]
    monthly = calculate(history, d, [], settings)
    assert all(near(region_new(monthly, 0)[m], g.monthly[m]) for m in range(12))

    g.method = "pipeline"
    g.pipe.created, g.pipe.win, g.pipe.cycle = [10_000.0 * (m + 1) for m in range(12)], 20.0, 3
    pipeline = calculate(history, d, [], settings)
    # months before the cycle: the open deals, ARR x probability (deal C closes after the cycle and is not used) ...
    assert [round(v) for v in region_new(pipeline, 0)[:3]] == [50_000, 0, 50_000]
    # ... later months: pipeline created three months earlier x win rate
    assert all(near(region_new(pipeline, 0)[m], g.pipe.created[m - 3] * 0.2) for m in range(3, 12))

    deal = {"name": "Mine", "region": 0, "product": 1, "arr": 80_000, "month": 4, "prob": 50}
    for method, before in (("runrate", runrate), ("monthly", monthly), ("pipeline", pipeline)):
        g.method = method
        d.deals = []
        plain = calculate(history, d, [], settings)
        d.deals = Drivers.model_validate({**d.model_dump(), "deals": [deal]}).deals
        added = calculate(history, d, [], settings)
        assert [round(a - b) for a, b in zip(region_new(added, 0), region_new(plain, 0), strict=True)] == [0] * 4 + [40_000] + [0] * 7
        assert near(sum(region_new(plain, 0)), sum(region_new(before, 0)))


# ----------------------------------------------------------------------------- FS-22: people


def test_attrition_cost_per_head_merit_and_commission_change_payroll_as_the_formulas_say():
    history, settings = fixture_history()
    d = fixture_drivers()
    p = d.people.depts[0]
    p.hires, p.attrA, p.cph, d.people.merit, d.people.commission = [2.0] * 12, 12.0, 10_000.0, 5.0, 8.0
    r = calculate(history, d, [], settings)
    jan = history.jan_index
    hc = history.hc[0]
    account = history.dims.departments[0].payroll_account
    for m in range(12):
        leave = hc * 12 / 1200
        close = hc + 2 - leave
        cph = 10_000 * (1.05 if jan is not None and m >= jan else 1.0)
        assert near(r.operating.dept[0].leave[m], leave) and near(r.operating.dept[0].close[m], close)
        assert near(r.pl[account][m], (hc + close) / 2 * cph, 0.5)
        b = r.operating.bridge
        assert near(r.pl[history.dims.commission_account][m], (b["nb"][m] + b["exp"][m]) * 0.08, 0.5)
        hc = close


def test_the_preset_sentence_uses_the_engines_multipliers():
    assert preset_text("base") is None
    assert preset_text("up") == "Upside is Base with new business × 1.15, churn × 0.85, expansion × 1.10."
    assert preset_text("down") == (
        "Downside is Base with new business × 0.70, churn × 1.60, expansion × 0.80, EUR/USD 1.20 in the last month."
    )


# ----------------------------------------------------------------------------- on the database


def calc(c, headers, **body) -> dict:
    r = c.post("/api/forecast/calculate", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def scenario(answer: dict, sid: str) -> dict:
    return next(s for s in answer["scenarios"] if s["id"] == sid)


@pytest.mark.db
def test_the_context_carries_the_departments_and_open_deals(session):  # noqa: F811
    from app import db

    c, headers, _ = session
    body = c.get("/api/forecast/context", headers=headers).json()
    ctx = context.get()
    assert [d["name"] for d in body["dims"]["departments"]] == [d.name for d in ctx.history.dims.departments]
    with db.connection() as conn:
        key = int(ctx.history.as_of.strftime("%Y%m%d"))
        headcount_sql = "SELECT SUM(Headcount) FROM [demo].[Headcount] WHERE ScenarioKey = 1 AND DateKey = ?"
        headcount = conn.cursor().execute(headcount_sql, key).fetchone()[0]
        count, arr = conn.cursor().execute(
            "SELECT COUNT(*), SUM(ARR) FROM [demo].[PipelineDeal] WHERE ExpectedCloseDateKey > ? AND ExpectedCloseDateKey <= ?",
            key,
            int(ctx.history.months[-1].strftime("%Y%m%d")),
        ).fetchone()
    assert sum(d["headcountNow"] for d in body["dims"]["departments"]) == pytest.approx(float(headcount))
    assert len(body["openDeals"]) == count and sum(d["arr"] for d in body["openDeals"]) == pytest.approx(float(arr))
    assert all(0 <= d["month"] < 12 and 0 <= d["probPct"] <= 100 and d["stage"] for d in body["openDeals"])


@pytest.mark.db
def test_default_new_business_seasonality_is_last_years_pattern(session):  # noqa: F811
    c, headers, _ = session
    defaults = c.get("/api/forecast/drivers/default", headers=headers).json()
    a = context.get().actuals
    company = [sum(a.nb[r][m] for r in range(len(a.dims.regions))) for m in range(12)]
    mean = sum(company) / 12
    assert defaults["seasNB"] == pytest.approx([v / mean for v in company])


@pytest.mark.db
def test_each_scenario_says_its_drivers_and_the_default_reference(session):  # noqa: F811
    c, headers, _ = session
    defaults = Drivers.model_validate(c.get("/api/forecast/drivers/default", headers=headers).json())
    for sid in ("base", "up", "down"):
        answer = calc(c, headers, selected=sid)
        expected = defaults if sid == "base" else apply_preset(defaults, sid)
        assert Drivers.model_validate(answer["drivers"]) == expected
        # with default drivers "vs default drivers" is zero everywhere
        assert answer["reference"] == scenario(answer, sid)["kpis"]
        assert (answer["presetText"] is None) == (sid == "base")
        # and sending the defaults explicitly changes no number
        explicit = calc(c, headers, selected=sid, drivers=defaults.model_dump())
        assert explicit["scenarios"] == answer["scenarios"] and explicit["detail"] == answer["detail"]


@pytest.mark.db
def test_the_output_tables_reconcile(session):  # noqa: F811
    c, headers, _ = session
    answer = calc(c, headers)
    detail, base = answer["detail"], scenario(answer, "base")
    ctx = context.get()
    dims = ctx.history.dims
    for m in range(12):
        for b in [detail["arrBridge"], *detail["arrBridgeByRegion"]]:
            assert near(b["open"][m] + b["nb"][m] + b["exp"][m] + b["up"][m] - b["con"][m] - b["churn"][m], b["close"][m])
        assert near(sum(b["close"][m] for b in detail["arrBridgeByRegion"]), base["series"]["arr"][m])
        assert near(sum(p[m] for p in detail["subscriptionByProduct"]), detail["pl"]["4010"][m])
        assert near(sum(detail["pl"][c][m] for c in dims.revenue_accounts), base["series"]["revenue"][m])
        pay = sum(detail["pl"][a.code][m] for a in dims.accounts if a.kind == "pay")
        departments = sum(d["payroll"][m] for d in detail["departments"])
        assert near(departments + detail["pl"][dims.commission_account][m], pay)
        assert near(sum(d["close"][m] for d in detail["departments"]), detail["headcountTotal"][m])


@pytest.mark.db
def test_a_changed_driver_reaches_every_page_and_survives_a_reload(session):  # noqa: F811
    c, headers, _ = session
    before = calc(c, headers)
    d = c.get("/api/forecast/drivers/default", headers=headers).json()
    d["regions"][0]["churnA"] *= 4  # far beyond 25%, with no comment
    d["regions"][1]["method"] = "pipeline"
    d["deals"] = [{"name": "Test deal", "region": 2, "product": 1, "arr": 500_000, "month": 3, "prob": 80}]
    d["people"]["depts"][4]["hires"][2] = 15
    d["seasNB"] = [1.0] * 12
    state = {"drivers": d}
    assert c.put("/api/forecast/drafts/current", json=state, headers=headers).status_code == 200

    stored = c.get("/api/forecast/drafts/current", headers=headers).json()
    assert Drivers.model_validate(stored["drivers"]) == Drivers.model_validate(d)  # a reload restores exactly what was typed

    after = calc(c, headers, drivers=stored["drivers"])
    base = scenario(after, "base")
    assert base["kpis"]["revenue"] != scenario(before, "base")["kpis"]["revenue"]
    assert after["reference"] == scenario(before, "base")["kpis"]  # the reference does not move with the drivers
    assert scenario(after, "up")["kpis"]["revenue"] != scenario(before, "up")["kpis"]["revenue"]  # Upside follows Base
    assert any(a["id"] == "drv-0-churnA" for a in after["attention"])
    page = c.get("/api/forecast/baseline", headers=headers).json()
    if page["available"]:  # the Baseline comparison reads the same revenue: its three accounts add up to the scenario's
        revenue = [s["key"] for s in page["series"] if s["account"] in ("4010", "4020", "4030")]
        body = {"drivers": stored["drivers"]}
        got = [c.post("/api/forecast/baseline/compare", json={"series": k, **body}, headers=headers).json() for k in revenue]
        assert sum(o["drivers"] for o in got) == pytest.approx(base["kpis"]["revenue"], abs=1.0)

    pl = c.post("/api/forecast/pl", json={"drivers": stored["drivers"], "compare": "none"}, headers=headers).json()
    rows = {r["id"]: r for r in pl["rows"]}
    assert sum(rows["rev"]["forecast"]) == pytest.approx(base["kpis"]["revenue"])
    assert sum(rows["eb"]["forecast"]) == pytest.approx(base["kpis"]["ebitda"])

    csv = c.get("/api/forecast/export/pl.csv", params={"compare": "none"}, headers=headers)
    assert csv.status_code == 200
    cells = next(line for line in csv.text.splitlines() if line.startswith("Revenue,")).split(",")
    # the label, 12 actual months, then the 12 forecast months of the saved draft
    assert [float(v) for v in cells[13:25]] == pytest.approx(base["series"]["revenue"], abs=0.01)


@pytest.mark.db
def test_a_severe_driver_reaches_the_covenant_rule(session):  # noqa: F811
    c, headers, _ = session
    d = c.get("/api/forecast/drivers/default", headers=headers).json()
    for g in d["regions"]:
        g["churnA"] = 60.0
    assert any(a["id"] == "cov-base" for a in calc(c, headers, drivers=d)["attention"])
    assert not any(a["id"] == "cov-base" for a in calc(c, headers)["attention"])
