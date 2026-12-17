"""Engine unit tests (no database): FS-02 invariants, the specification rules the mockup does not have, validation.

Inputs are the fixed history and drivers of the golden fixture (a stand-in for the database).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest
from pydantic import ValidationError
from test_engine_golden import FIXTURE, fixture_history

from engine import PRESETS, Adjustment, Drivers, apply_preset, calculate, calculate_all
from engine.core import apply_adjustments, run_cash, run_operations
from engine.kpis import covenants
from engine.state import CovenantSettings, EngineSettings, OpenDeal

CASES = {c["name"]: c for c in FIXTURE["cases"]}


def drivers(name: str = "defaults") -> Drivers:
    return Drivers.model_validate(CASES[name]["drivers"])


def close(a: float, b: float, tol: float = 0.01) -> bool:
    return abs(a - b) <= tol


# ----------------------------------------------------------------------------- FS-02: invariants for every scenario


@pytest.fixture(scope="module")
def all_scenarios():
    history, settings = fixture_history()
    out = {}
    for name in ("defaults", "changed drivers with every adjustment type"):
        d = drivers(name)
        adj = [Adjustment.model_validate(a) for a in CASES[name]["adjustments"]]
        out[name] = (history, settings, calculate_all(history, d, adj, settings))
    return out


def test_scenarios_are_base_upside_downside(all_scenarios):
    for _, _, results in all_scenarios.values():
        assert list(results) == list(PRESETS)


def test_arr_bridge_closes_and_rolls(all_scenarios):
    for history, _, results in all_scenarios.values():
        opening = sum(sum(row) for row in history.arr)
        for r in results.values():
            for b in [r.operating.bridge, *r.operating.bridge_by_region]:
                for m in range(12):
                    assert close(b["open"][m] + b["nb"][m] + b["exp"][m] + b["up"][m] - b["con"][m] - b["churn"][m], b["close"][m])
                    if m:
                        assert close(b["open"][m], b["close"][m - 1])
            assert close(r.operating.bridge["open"][0], opening)


def test_subscription_revenue_is_average_arr_over_twelve(all_scenarios):
    """pl[4010] = (open + close) / 24 per cell. With the dollar flat the sum over cells equals the bridge totals."""
    history, _, results = all_scenarios["defaults"]
    for r in results.values():
        if r.id == "down":
            continue  # the downside moves the dollar, which changes North America's euro revenue on purpose
        b = r.operating.bridge
        for m in range(12):
            assert close(r.operating.pl["4010"][m], (b["open"][m] + b["close"][m]) / 24)


def test_cash_rolls_forward(all_scenarios):
    for history, _, results in all_scenarios.values():
        for r in results.values():
            c = r.cash
            assert close(c.open[0], history.cash)
            for m in range(12):
                assert close(c.close[m], c.open[m] + c.net[m])
                assert close(c.net[m], c.rc[m] - c.pay[m] - c.sup_t[m] - c.tax[m] - c.capex[m] + c.interest[m])
                assert close(c.fcf[m], c.net[m] - c.interest[m])
                if m:
                    assert close(c.open[m], c.close[m - 1])


def test_ebitda_is_revenue_minus_costs(all_scenarios):
    for history, _, results in all_scenarios.values():
        revenue_codes = history.dims.revenue_accounts
        for r in results.values():
            for m in range(12):
                rev = sum(r.pl[c][m] for c in revenue_codes)
                cost = sum(v[m] for code, v in r.pl.items() if code not in revenue_codes)
                assert close(r.ebitda[m], rev - cost)
                assert close(r.revenue[m], rev)


def test_headcount_rolls(all_scenarios):
    for history, _, results in all_scenarios.values():
        for r in results.values():
            for i, dept in enumerate(r.operating.dept):
                for m in range(12):
                    assert close(dept.close[m], dept.open[m] + dept.hires[m] - dept.leave[m])
                    assert close(dept.open[m], history.hc[i] if m == 0 else dept.close[m - 1])


def test_the_engine_is_deterministic():
    history, settings = fixture_history()
    d = drivers()
    a = calculate(history, d, [], settings)
    b = calculate(history, d, [], settings)
    assert a.pl == b.pl and a.cash.close == b.cash.close


def test_upside_beats_base_beats_downside(all_scenarios):
    _, _, results = all_scenarios["defaults"]
    assert results["up"].kpis.revenue > results["base"].kpis.revenue > results["down"].kpis.revenue
    assert results["up"].kpis.arr_end > results["base"].kpis.arr_end > results["down"].kpis.arr_end


def test_presets_apply_the_section_5_5_multipliers():
    base = drivers()
    up, down = apply_preset(base, "up"), apply_preset(base, "down")
    for g0, gu, gd in zip(base.regions, up.regions, down.regions, strict=True):
        assert close(gu.nb, g0.nb * 1.15, 1e-6) and close(gd.nb, g0.nb * 0.70, 1e-6)
        assert close(gu.churnA, g0.churnA * 0.85, 1e-6) and close(gd.churnA, g0.churnA * 1.6, 1e-6)
        assert close(gu.expA, g0.expA * 1.1, 1e-6) and close(gd.expA, g0.expA * 0.8, 1e-6)
    assert down.fx.end == 1.20 and up.fx.end == base.fx.end
    assert base.regions[0].nb == drivers().regions[0].nb  # the base drivers are not changed by making presets


# ----------------------------------------------------------------------------- specification rules the mockup does not have


def _pipeline_drivers(cycle: int) -> Drivers:
    d = drivers().model_copy(deep=True)
    g = d.regions[0]
    g.method = "pipeline"
    g.pipe.cycle, g.pipe.win, g.pipe.created = cycle, 25.0, [100_000.0] * 12
    d.prodMix = [50.0, 30.0, 20.0]
    return d


def test_pipeline_uses_open_deals_until_the_cycle_has_passed():
    """Section 4.2: months before `cycle` take the open deals (ARR x probability, in the deal's own product); later months
    take created x win rate, lagged by the cycle, split by the product mix."""
    history, _ = fixture_history()
    history = replace(
        history,
        open_deals=(OpenDeal("D1", 0, 0, 0, 400_000, 0.5), OpenDeal("D2", 0, 1, 1, 100_000, 1.0), OpenDeal("D3", 1, 0, 0, 900_000, 0.5)),
    )
    op = run_operations(history, _pipeline_drivers(cycle=2))
    nb = op.bridge_by_region[0]["nb"]
    assert close(nb[0], 200_000) and close(nb[1], 100_000)  # open deals only
    for m in range(2, 12):
        assert close(nb[m], 100_000 * 0.25)  # created x win rate
    # a deal of another region does not enter this region; region 1 is a run-rate region and ignores open deals entirely
    g1 = drivers().regions[1]
    assert close(op.bridge_by_region[1]["nb"][0], g1.nb * drivers().seasNB[0])


def test_a_cycle_of_twelve_months_uses_open_deals_for_the_whole_window():
    history, _ = fixture_history()
    history = replace(history, open_deals=(OpenDeal("D", 0, 2, 5, 300_000, 0.4),))
    nb = run_operations(history, _pipeline_drivers(cycle=12)).bridge_by_region[0]["nb"]
    assert close(nb[5], 120_000) and sum(nb) == pytest.approx(120_000)


def test_deals_added_by_the_visitor_come_on_top_of_every_method():
    import copy

    history, _ = fixture_history()
    raw = copy.deepcopy(CASES["defaults"]["drivers"])
    raw["regions"][1]["method"] = "monthly"
    raw["deals"] = [
        {"name": "X", "region": 0, "product": 0, "arr": 250_000, "month": 3, "prob": 40},  # a run-rate region
        {"name": "Y", "region": 1, "product": 2, "arr": 100_000, "month": 7, "prob": 100},  # a monthly-entry region
    ]
    with_deals = run_operations(history, Drivers.model_validate(raw))
    without = run_operations(history, Drivers.model_validate(raw | {"deals": []}))
    assert close(with_deals.bridge_by_region[0]["nb"][3] - without.bridge_by_region[0]["nb"][3], 100_000)  # 250,000 x 40%
    assert close(with_deals.bridge_by_region[1]["nb"][7] - without.bridge_by_region[1]["nb"][7], 100_000)
    assert close(with_deals.bridge_by_region[0]["nb"][4], without.bridge_by_region[0]["nb"][4])  # other months untouched


def test_price_increase_applies_in_the_january_of_the_window():
    history, _ = fixture_history()
    janx = history.jan_index
    assert janx is not None and history.months[janx].month == 1
    up = run_operations(history, drivers()).bridge["up"]
    assert [m for m in range(12) if up[m] > 0] == [janx]


def test_merit_applies_from_january_onward():
    history, _ = fixture_history()
    d = drivers()
    op = run_operations(history, d)
    janx = history.jan_index
    for i, dept in enumerate(op.dept):
        base = d.people.depts[i].cph
        assert close(dept.cph[janx - 1], base) and close(dept.cph[janx], base * (1 + d.people.merit / 100))


def test_an_adjustment_that_makes_a_line_negative_is_flagged():
    history, settings = fixture_history()
    big = Adjustment.model_validate(
        {"id": 1, "acc": "6040", "months": [0], "type": "decrease", "unit": "eur", "amount": 50_000_000, "comment": "test"}
    )
    r = calculate(history, drivers(), [big], settings)
    assert "negative_line" in r.flags
    assert "negative_line" not in calculate(history, drivers(), [], settings).flags


def test_drivers_must_fit_the_dimensions():
    history, settings = fixture_history()
    short = drivers().model_copy(deep=True)
    short.regions = short.regions[:3]
    with pytest.raises(ValueError, match="regions"):
        calculate(history, short, [], settings)


# ----------------------------------------------------------------------------- adjustments (section 4.5)


def test_adjustment_types_by_hand():
    pl0 = {"X": [100.0] * 12}
    mk = lambda **k: Adjustment.model_validate({"id": 1, "acc": "X", "comment": "c", **k})  # noqa: E731
    pl, _ = apply_adjustments(pl0, [mk(months=[0, 1], type="increase", unit="eur", amount=50)])
    assert pl["X"][:3] == [150, 150, 100]
    pl, _ = apply_adjustments(pl0, [mk(months=[0, 1], type="increase", unit="eur", amount=50, spread="total")])
    assert pl["X"][:2] == [125, 125]
    pl, _ = apply_adjustments(pl0, [mk(months=[2], type="decrease", unit="pct", amount=10)])
    assert pl["X"][2] == 90
    pl, _ = apply_adjustments(pl0, [mk(months=[0, 1], type="replace", unit="eur", amount=70)])
    assert pl["X"][:2] == [70, 70]
    pl, cells = apply_adjustments(pl0, [mk(months=[0, 1], type="shift", unit="pct", amount=20, target=5)])
    assert pl["X"][0] == 80 and pl["X"][1] == 80 and pl["X"][5] == 140 and sum(pl["X"]) == 1200
    assert [i for i, _ in cells.cells[("X", 5)]] == [1]
    pl, _ = apply_adjustments(pl0, [mk(months=[0], type="increase", unit="eur", amount=5, on=False)])
    assert pl["X"] == pl0["X"]


def test_adjustment_validation():
    base = {"id": 1, "acc": "6040", "months": [3], "type": "increase", "unit": "eur", "amount": 10, "comment": "why"}
    Adjustment.model_validate(base)
    for bad in (
        {"months": []},  # no month
        {"months": [12]},  # outside the window
        {"months": [3, 3]},  # repeated month
        {"amount": 0},  # zero amount
        {"comment": ""},  # missing comment
        {"type": "shift", "target": 3},  # shift target inside the source months
        {"surprise": 1},  # unknown field
    ):
        with pytest.raises(ValidationError):
            Adjustment.model_validate(base | bad)
    Adjustment.model_validate(base | {"type": "replace", "amount": 0})  # replacing with zero is allowed


def test_driver_validation_is_strict():
    good = CASES["defaults"]["drivers"]
    Drivers.model_validate(good)
    for mutate in (
        lambda d: d["seasNB"].pop(),
        lambda d: d["regions"][0].update(method="magic"),
        lambda d: d["regions"][0].update(churnA=-1),
        lambda d: d.update(extra=1),
        lambda d: d["costs"]["acc"]["6040"]["seas"].append(1),
        lambda d: d["fx"].update(start=0),
        lambda d: d.update(deals=[{"name": "x", "region": 0, "product": 0, "arr": 1, "month": 12, "prob": 50}]),
        lambda d: d["people"]["depts"][0].update(hires=[500] * 12),
    ):
        import copy

        bad = copy.deepcopy(good)
        mutate(bad)
        with pytest.raises(ValidationError):
            Drivers.model_validate(bad)


# ----------------------------------------------------------------------------- covenants (section 4.8)


def test_the_stepped_minimum_ebitda_schedule():
    cov = CovenantSettings(
        {date(2026, 12, 31): 2.5e6, date(2027, 3, 31): 2.75e6, date(2027, 6, 30): 3.0e6, date(2027, 9, 30): 3.35e6}, 3.35e6, 5e6, 3.0
    )
    assert cov.min_ltm_for(date(2026, 12, 31)) == 2.5e6
    assert cov.min_ltm_for(date(2027, 6, 30)) == 3.0e6
    assert cov.min_ltm_for(date(2028, 3, 31)) == 3.35e6  # flat after the last scheduled date
    assert cov.min_ltm_for(date(2027, 1, 31)) == 2.5e6  # between steps: the nearest earlier step
    assert CovenantSettings({}, None, 5e6, 3.0).min_ltm_for(date(2027, 3, 31)) is None


def test_covenant_tests_use_the_ltm_window_and_each_quarters_threshold():
    history, settings = fixture_history()
    history = replace(history, ebitda_history=[100_000.0] * 12)
    cov = CovenantSettings(
        {date(2026, 12, 31): 1.0e6, date(2027, 3, 31): 9.9e9}, 1.0e6, 50e6, 3.0
    )  # impossible March step, impossible liquidity
    settings = replace(settings, covenants=cov)
    r = calculate(history, drivers(), [], settings)
    tests = covenants(history, r.pl, r.cash, settings)
    assert [t.test_date for t in tests] == [date(2026, 12, 31), date(2027, 3, 31), date(2027, 6, 30), date(2027, 9, 30)]
    first = tests[0]  # December: 9 history months + 3 forecast months (Oct, Nov, Dec of 2026 are window months 0..2)
    assert close(first.ltm_ebitda, 100_000 * 9 + sum(r.ebitda[:3]), 0.5)
    assert tests[1].min_ltm_ebitda == 9.9e9 and not tests[1].ltm_ok  # that quarter's own threshold
    assert tests[2].min_ltm_ebitda == 1.0e6  # after the last scheduled date: flat
    assert all(not t.liquidity_ok for t in tests)  # lowest cash in the quarter is far below 50M
    assert all(t.leverage_ok for t in tests)  # net cash: nothing to test
    assert all(not t.ok for t in tests)
    assert tests[0].min_cash == min(r.cash.close[:3])


def test_downside_has_the_lowest_ltm_ebitda_in_every_test_quarter(all_scenarios):
    history, settings, results = all_scenarios["defaults"]
    cov = CovenantSettings({date(2026, 12, 31): 2.5e6}, 2.5e6, 5e6, 3.0)
    settings = replace(settings, covenants=cov)
    fresh = calculate_all(history, drivers(), [], settings)
    # the downside has the lowest LTM EBITDA in every test quarter
    for i in range(len(fresh["base"].covenants)):
        assert fresh["down"].covenants[i].ltm_ebitda <= fresh["base"].covenants[i].ltm_ebitda <= fresh["up"].covenants[i].ltm_ebitda


def test_cash_uses_only_settings_it_is_given():
    """The working-capital parameters are inputs of the engine, never typed by the visitor (section 4.7)."""
    history, settings = fixture_history()
    op = run_operations(history, drivers())
    faster = replace(settings, collect=(1.0, 0.0))  # customers pay after one month
    slow = run_cash(history, op.pl, op, settings)
    quick = run_cash(history, op.pl, op, faster)
    assert quick.close[3] != slow.close[3]
    assert isinstance(settings, EngineSettings)
