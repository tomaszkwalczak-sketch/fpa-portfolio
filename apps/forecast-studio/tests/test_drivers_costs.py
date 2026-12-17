"""Milestone 4.3b, the Drivers page (Costs, Capex, FX): FS-20 (cost seasonality), FS-23, FS-24 and FS-25.

The engine rules are checked by hand on the golden fixture (no database). The database tests check what the three tabs read (the last
12 months of every cost account under every method, the two exchange rates), that a cost or capex change reaches the P&L, the export,
the covenant rules but not the revenue series of the Baseline comparison, that FX reaches that comparison as well, and that the totals
reconcile.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from test_baseline_api import Level, stored_run  # noqa: F401  (fixture)
from test_drivers_page import calc, near, scenario
from test_engine import drivers as fixture_drivers
from test_engine_golden import fixture_history
from test_sessions import fake_turnstile, tidy  # noqa: F401  (fixtures)
from test_view_api import session  # noqa: F401  (fixture)

from app import context
from app.context_api import _budget_rate
from app.defaults import COST_METHOD
from engine import Drivers, calculate
from engine.drivers import CapexOneOff, CostOneOff

API = "/api/forecast"


def revenue_of(result) -> list[float]:
    return result.revenue


def averages(result, history) -> tuple[list[float], list[float]]:
    """(average headcount of all departments, of R&D) per forecast month."""
    depts = result.operating.dept
    avg = [[(d.open[m] + d.close[m]) / 2 for m in range(12)] for d in depts]
    rd = next(i for i, d in enumerate(history.dims.departments) if d.role == "rd")
    return [sum(a[m] for a in avg) for m in range(12)], avg[rd]


# ----------------------------------------------------------------------------- FS-20 and FS-23: methods, seasonality, one-offs


def _plain_drivers():
    d = fixture_drivers()
    d.fx.start = d.fx.end = fixture_history()[0].fx_ref  # no currency effect: hosting is its method and nothing else
    d.costs.oneoffs = []
    return d


def test_each_cost_method_times_seasonality():
    history, settings = fixture_history()
    d = _plain_drivers()
    hosting = history.dims.hosting_account
    pattern = [1.0 + m / 10 for m in range(12)]
    rd_code = next(c for c in d.costs.acc if history.dims.account(c).function == "R&D" and c != hosting)
    other = next(c for c in d.costs.acc if history.dims.account(c).function != "R&D" and c != hosting)
    subscription, usage, _ = history.dims.revenue_accounts
    for method, val, code in (
        ("fixed", 1000.0, other),
        ("pctRev", 3.0, other),
        ("pctRev", 3.0, hosting),
        ("perHead", 50.0, other),
        ("perHead", 50.0, rd_code),
    ):
        d.costs.acc[code].method, d.costs.acc[code].val, d.costs.acc[code].seas = method, val, pattern
        r = calculate(history, d, [], settings)
        total_avg, rd_avg = averages(r, history)
        if method == "fixed":
            base = [1.0] * 12
        elif method == "pctRev":
            hosting_base = [r.pl[subscription][m] + r.pl[usage][m] for m in range(12)]
            base = [v / 100 for v in (hosting_base if code == hosting else revenue_of(r))]
        else:
            base = rd_avg if code == rd_code else total_avg
        assert r.pl[code] == pytest.approx([val * base[m] * pattern[m] for m in range(12)]), (method, code)


def test_flat_seasonality_and_one_off_costs():
    history, settings = fixture_history()
    d = _plain_drivers()
    code = list(d.costs.acc)[-1]
    d.costs.acc[code].method, d.costs.acc[code].val = "fixed", 700.0
    d.costs.acc[code].seas = [1.0] * 12  # "Flat"
    flat = calculate(history, d, [], settings)
    assert flat.pl[code] == pytest.approx([700.0] * 12)

    d.costs.oneoffs = [CostOneOff(acc=code, month=3, amt=5000, desc="fair"), CostOneOff(acc=code, month=3, amt=1000, desc="stand")]
    with_one_off = calculate(history, d, [], settings)
    assert with_one_off.pl[code] == pytest.approx([700.0 + (6000 if m == 3 else 0) for m in range(12)])
    others = [c for c in flat.pl if c != code]
    assert all(with_one_off.pl[c] == pytest.approx(flat.pl[c]) for c in others)  # one account, one month
    assert with_one_off.ebitda[3] == pytest.approx(flat.ebitda[3] - 6000)


# ----------------------------------------------------------------------------- FS-24: capex


def test_capex_formula_reduces_cash_and_free_cash_flow_but_not_ebitda():
    history, settings = fixture_history()
    d = fixture_drivers()
    d.capex.oneoffs = []
    before = calculate(history, d, [], settings)
    d.capex.pct, d.capex.perHire = d.capex.pct + 2, d.capex.perHire + 500
    d.capex.oneoffs = [CapexOneOff(month=2, amt=150_000, desc="office")]
    after = calculate(history, d, [], settings)

    hires = after.operating.hires_total
    for m in range(12):
        projects = 150_000 if m == 2 else 0
        expected = after.revenue[m] * d.capex.pct / 100 + hires[m] * d.capex.perHire + projects
        assert near(after.operating.capex["tot"][m], expected) and near(after.cash.capex[m], expected)
    extra = [a - b for a, b in zip(after.cash.capex, before.cash.capex, strict=True)]
    assert after.ebitda == pytest.approx(before.ebitda) and after.pl == before.pl
    assert after.cash.fcf == pytest.approx([f - x for f, x in zip(before.cash.fcf, extra, strict=True)])
    assert after.cash.close[-1] < before.cash.close[-1] - sum(extra) + 0.01  # less cash, and less interest on it


# ----------------------------------------------------------------------------- FS-25: currency


def test_the_rate_path_moves_north_america_and_hosting():
    history, settings = fixture_history()
    history = replace(history, fx_ref=1.10)
    d = fixture_drivers()
    d.fx.start, d.fx.end, d.fx.naUsd, d.fx.hostUsd = 1.10, 1.10, 100.0, 60.0
    d.costs.oneoffs = []
    flat = calculate(history, d, [], settings)
    d.fx.end = 1.21
    moved = calculate(history, d, [], settings)

    rate = [1.10 + 0.11 * m / 11 for m in range(12)]
    factor = [1.10 / r for r in rate]
    assert moved.operating.fx["rate"] == pytest.approx(rate)
    assert moved.operating.bridge == flat.operating.bridge  # ARR stays at the last actual rate
    na_flat, na_moved = flat.operating.fx["naEur"], moved.operating.fx["naEur"]
    assert na_moved == pytest.approx([na_flat[m] * factor[m] for m in range(12)])  # all of it billed in dollars
    hosting = history.dims.hosting_account
    assert moved.pl[hosting] == pytest.approx([flat.pl[hosting][m] * (0.4 + 0.6 * factor[m]) for m in range(12)])
    subscription = history.dims.revenue_accounts[0]
    assert moved.pl[subscription] == pytest.approx([flat.pl[subscription][m] - na_flat[m] + na_moved[m] for m in range(12)])


def test_the_budget_rate_is_optional():
    class Stub:
        def __init__(self, **settings):
            self.settings = settings

    assert _budget_rate(Stub(**{"Fx.BudgetRateUsd": "1.08"})) == 1.08
    # the API may run before migration V018 is applied, and a wrong value must not break the page
    assert _budget_rate(Stub()) is None
    assert _budget_rate(Stub(**{"Fx.BudgetRateUsd": "n/a"})) is None
    assert _budget_rate(Stub(**{"Fx.BudgetRateUsd": "0"})) is None


# ----------------------------------------------------------------------------- on the database: what the tabs read


@pytest.mark.db
def test_the_context_describes_the_last_12_months_of_every_cost_account_under_every_method(session):  # noqa: F811
    c, headers, _ = session
    body = c.get(f"{API}/context", headers=headers).json()
    a = context.get().actuals
    accounts = body["dims"]["accounts"]
    assert len(accounts) == 18 and [x["name"] for x in accounts] == [x.name for x in a.dims.accounts]
    assert sorted(body["costHistory"]) == sorted(x["code"] for x in accounts if x["kind"] == "np")

    rev = [sum(a.pl[code][m] for code in a.dims.revenue_accounts) for m in range(12)]
    hosting_base = [a.pl[a.dims.revenue_accounts[0]][m] + a.pl[a.dims.revenue_accounts[1]][m] for m in range(12)]
    heads = [[(row[m] + row[m + 1]) / 2 for m in range(12)] for row in a.hc_series]
    total_heads = [sum(d[m] for d in heads) for m in range(12)]
    rd_heads = [sum(heads[i][m] for i, d in enumerate(a.dims.departments) if d.role == "rd") for m in range(12)]
    for code, by_method in body["costHistory"].items():
        bases = {
            "pctRev": [v / 100 for v in (hosting_base if code == a.dims.hosting_account else rev)],
            "perHead": rd_heads if a.dims.account(code).function == "R&D" else total_heads,
            "fixed": [1.0] * 12,
        }
        for method, ref in by_method.items():  # value x its own base x pattern gives back last year, month by month
            again = [ref["val"] * bases[method][m] * ref["seas"][m] for m in range(12)]
            assert again == pytest.approx(a.pl[code], rel=1e-9), (code, method)

    defaults = c.get(f"{API}/drivers/default", headers=headers).json()
    for code, cost in defaults["costs"]["acc"].items():  # FS-20: the default is last year's pattern
        ref = body["costHistory"][code][COST_METHOD[code]]
        assert cost["method"] == COST_METHOD[code]
        assert cost["val"] == ref["val"] and cost["seas"] == ref["seas"] == cost["py"]

    assert body["fxActualRate"] == defaults["fx"]["start"] == defaults["fx"]["end"]
    assert body["fxBudgetRate"] == 1.08


@pytest.mark.db
def test_the_cost_and_capex_tables_reconcile(session):  # noqa: F811
    c, headers, _ = session
    d = c.get(f"{API}/drivers/default", headers=headers).json()
    d["costs"]["oneoffs"] = [{"acc": "6040", "month": 2, "amt": 40_000, "desc": "Conference"}]
    d["capex"]["oneoffs"] = [{"month": 4, "amt": 150_000, "desc": "Office move"}]
    adjustment = {"id": 1, "acc": "6040", "months": [5], "type": "increase", "amount": 7000, "comment": "t"}
    answer = calc(c, headers, drivers=d, adjustments=[adjustment])
    detail, base = answer["detail"], scenario(answer, "base")
    accounts = context.get().history.dims.accounts
    functions = {a.function for a in accounts if a.kind != "rev"}
    for m in range(12):
        costs = sum(detail["pl"][a.code][m] for a in accounts if a.kind != "rev")
        by_function = sum(detail["pl"][a.code][m] for f in functions for a in accounts if a.kind != "rev" and a.function == f)
        by_type = sum(detail["pl"][a.code][m] for kind in ("pay", "np") for a in accounts if a.kind == kind)
        assert near(by_function, costs) and near(by_type, costs)
        assert near(base["series"]["revenue"][m] - costs, base["series"]["ebitda"][m])
        capex = detail["capex"]
        assert near(capex["pct"][m] + capex["hire"][m] + capex["one"][m], capex["tot"][m])
        assert near(detail["cash"]["capex"][m], capex["tot"][m])
        assert near(detail["cash"]["netCashFlow"][m] - detail["cash"]["interest"][m], detail["cash"]["freeCashFlow"][m])
        assert near(detail["cash"]["closing"][m], base["series"]["cash"][m])

    pl = c.post(f"{API}/pl", json={"drivers": d, "adjustments": [adjustment], "compare": "none"}, headers=headers).json()
    rows = {r["id"]: r for r in pl["rows"]}
    assert sum(rows["eb"]["forecast"]) == pytest.approx(base["kpis"]["ebitda"])
    assert rows["6040"]["forecast"] == pytest.approx(detail["pl"]["6040"])


@pytest.mark.db
def test_the_currency_effect_adds_up_to_ebitda(session):  # noqa: F811
    c, headers, _ = session
    plain = calc(c, headers)
    assert plain["plConstantCurrency"] == plain["detail"]["pl"]  # the default drivers hold the last actual rate

    d = c.get(f"{API}/drivers/default", headers=headers).json()
    d["fx"]["end"] = 1.20
    answer = calc(c, headers, drivers=d)
    pl, flat = answer["detail"]["pl"], answer["plConstantCurrency"]
    dims = context.get().history.dims
    assert flat == plain["detail"]["pl"]  # the rate is the only change
    revenue = [sum(pl[code][m] - flat[code][m] for code in dims.revenue_accounts) for m in range(12)]
    hosting = [pl[dims.hosting_account][m] - flat[dims.hosting_account][m] for m in range(12)]
    follows = {a.code for a in dims.accounts if a.kind == "np" and a.code != dims.hosting_account and COST_METHOD[a.code] == "pctRev"}
    other = [sum(pl[code][m] - flat[code][m] for code in follows) for m in range(12)]
    ebitda = scenario(answer, "base")["series"]["ebitda"]
    constant = scenario(plain, "base")["series"]["ebitda"]
    assert all(near(ebitda[m] - constant[m], revenue[m] - hosting[m] - other[m]) for m in range(12))
    assert sum(revenue) < 0 and sum(hosting) < 0 and sum(other) < 0  # a stronger euro lowers all three
    unmoved = [a.code for a in dims.accounts if a.kind != "rev" and a.code not in follows and a.code != dims.hosting_account]
    assert all(pl[code] == pytest.approx(flat[code]) for code in unmoved)
    # a second visit to the rate field of Upside: its constant-currency view is its own, not Base's
    up = calc(c, headers, selected="up", drivers=d)
    assert up["plConstantCurrency"]["4010"] != answer["plConstantCurrency"]["4010"]


# ----------------------------------------------------------------------------- on the database: what a change reaches


@pytest.mark.db
def test_cost_and_capex_changes_reach_the_pl_the_export_and_a_reload(session):  # noqa: F811
    c, headers, _ = session
    before = scenario(calc(c, headers), "base")
    d = c.get(f"{API}/drivers/default", headers=headers).json()
    d["costs"]["acc"]["6220"]["val"] += 100_000
    d["costs"]["oneoffs"] = [{"acc": "6040", "month": 2, "amt": 40_000, "desc": "Conference"}]
    d["capex"]["oneoffs"] = [{"month": 4, "amt": 150_000, "desc": "Office move"}]
    assert c.put(f"{API}/drafts/current", json={"drivers": d}, headers=headers).status_code == 200
    stored = c.get(f"{API}/drafts/current", headers=headers).json()
    assert Drivers.model_validate(stored["drivers"]) == Drivers.model_validate(d)
    assert stored["ui"]["moved"] == []  # no roll, no notice

    answer = calc(c, headers, drivers=stored["drivers"])
    after = scenario(answer, "base")
    assert after["kpis"]["revenue"] == pytest.approx(before["kpis"]["revenue"])
    assert after["kpis"]["ebitda"] < before["kpis"]["ebitda"] - 1_000_000
    assert after["kpis"]["cashEnd"] < before["kpis"]["cashEnd"] - 1_000_000

    csv = c.get(f"{API}/export/pl.csv", params={"compare": "none"}, headers=headers).text.splitlines()

    def forecast_cells(label: str) -> list[float]:
        cells = next(line for line in csv if line.split(",")[0].strip() == label).split(",")
        return [float(v) for v in cells[13:25]]

    names = {a.code: a.name for a in context.get().history.dims.accounts}
    assert forecast_cells(names["6220"]) == pytest.approx(answer["detail"]["pl"]["6220"], abs=0.01)
    assert forecast_cells(names["6040"]) == pytest.approx(answer["detail"]["pl"]["6040"], abs=0.01)
    assert forecast_cells("EBITDA") == pytest.approx(after["series"]["ebitda"], abs=0.01)


@pytest.mark.db
def test_a_severe_cost_or_capex_change_reaches_the_covenant_rule(session):  # noqa: F811
    c, headers, _ = session
    assert not any(a["id"] == "cov-base" for a in calc(c, headers)["attention"])
    d = c.get(f"{API}/drivers/default", headers=headers).json()
    d["costs"]["acc"]["6220"]["val"] += 400_000  # EBITDA: the minimum LTM EBITDA covenant
    costly = calc(c, headers, drivers=d)
    assert any(a["id"] == "cov-base" for a in costly["attention"])
    assert any(not t["ltmOk"] for t in scenario(costly, "base")["covenants"])

    d = c.get(f"{API}/drivers/default", headers=headers).json()
    d["capex"]["oneoffs"] = [{"month": 0, "amt": 60_000_000, "desc": "Data centre"}]  # cash: the minimum liquidity covenant
    spent = calc(c, headers, drivers=d)
    assert any(a["id"] == "cov-base" for a in spent["attention"])
    covenants = scenario(spent, "base")["covenants"]
    assert any(not t["liquidityOk"] for t in covenants) and all(t["ltmOk"] for t in covenants)


@pytest.mark.db
def test_the_comparison_follows_fx_and_the_cost_rate_but_not_capex(session, stored_run):  # noqa: F811
    c, headers, _ = session
    stored_run(Level(1.2))
    regions = c.get(f"{API}/context", headers=headers).json()["dims"]["regions"]
    subscription = [f"4010:{r}" for r in regions]

    def drivers_of_series(drivers=None):
        body = {} if drivers is None else {"drivers": drivers}
        keys = [*subscription, "6220:All regions"]
        return {k: c.post(f"{API}/baseline/compare", json={"series": k, **body}, headers=headers).json()["drivers"] for k in keys}

    before = drivers_of_series()
    d = c.get(f"{API}/drivers/default", headers=headers).json()
    d["costs"]["acc"]["6220"]["val"] += 100_000  # a fixed account: 12 months of 100,000 more
    d["capex"]["pct"] += 5
    after = drivers_of_series(d)
    assert after["6220:All regions"] - before["6220:All regions"] == pytest.approx(1_200_000, abs=1)  # the cost series follows its rate
    assert all(after[k] == pytest.approx(before[k]) for k in subscription)  # revenue does not follow costs or capex

    d["fx"]["end"] = 1.25
    weaker = drivers_of_series(d)
    moved = [k for k in subscription if weaker[k] != pytest.approx(after[k])]
    assert len(moved) == 1 and weaker[moved[0]] < after[moved[0]]  # only the region billed partly in USD follows the exchange rate
