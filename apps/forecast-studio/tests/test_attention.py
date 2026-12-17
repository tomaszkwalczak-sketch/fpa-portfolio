"""FS-10, the seven "Needs attention" rules, on fixed inputs (no database).

The three rules that need the statistical baseline (anomaly, statistics gap, baseline fallback) are proved here on fixtures: the
baseline job and `plan.ModelRun` arrive in milestone 4.2, so live they stay silent until then. The four others run on live data.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date

import pytest
from pydantic import ValidationError
from test_engine_golden import FIXTURE, fixture_history

from app import attention
from app.attention import AttentionInput, ModelRunSummary, build_items
from app.schemas import AckIn
from app.series import ActualsCheck, ActualsCheckRow
from engine import Adjustment, Drivers, apply_preset, calculate_all
from engine.state import CovenantSettings

CASE = next(c for c in FIXTURE["cases"] if c["name"] == "defaults")


def base_drivers() -> Drivers:
    return Drivers.model_validate(CASE["drivers"])


def inputs(**changes) -> AttentionInput:
    history, settings = fixture_history()
    drivers = changes.pop("drivers", base_drivers())
    adjustments = changes.pop("adjustments", [])
    settings = changes.pop("settings", settings)
    results = calculate_all(history, drivers, adjustments, settings)
    base = dict(
        results=results,
        selected="base",
        drivers=drivers,
        defaults=base_drivers(),
        dims=history.dims,
        adjustments=adjustments,
        months=list(history.months),
        accounts={a.code: a.name for a in history.dims.accounts},
    )
    base.update(changes)
    return AttentionInput(**base)


def adjustment(**kw) -> Adjustment:
    data = dict(id=1, acc="6040", months=[3], type="increase", unit="eur", amount=1000, comment="because", on=True)
    data.update(kw)
    return Adjustment.model_validate(data)


def model_run(revenue: list[float], pct: float = 0.02, fallback: int = 0) -> ModelRunSummary:
    return ModelRunSummary(
        statistical_revenue=revenue,
        band_low=[v * (1 - pct) for v in revenue],
        band_high=[v * (1 + pct) for v in revenue],
        series_count=14,
        fallback_series=fallback,
        primary_method="ARIMA",
        fallback_method="Exponential smoothing",
    )


def ids(items) -> list[str]:
    return [i.id for i in items]


# ----------------------------------------------------------------------------- nothing fires on quiet inputs


def test_nothing_needs_attention_with_default_drivers_and_no_other_signals():
    assert build_items(inputs()) == []


# ----------------------------------------------------------------------------- 1. actuals miss


def check(actual: float, forecast: float) -> ActualsCheck:
    return ActualsCheck("FC Nov-26", date(2026, 11, 30), [ActualsCheckRow("EMEA", actual, forecast), ActualsCheckRow("APAC", 100.0, 100.5)])


def test_actuals_miss_fires_above_three_percent_and_links_to_the_pl():
    items = attention.actuals_miss(check(959.0, 1000.0))  # 4.1% below
    assert len(items) == 1
    item = items[0]
    assert item.severity == "amber" and item.target == {"page": "pl"}  # no list of regions: the P&L, which has no region view
    assert item.text == "Nov 26 actuals: EMEA subscription revenue was 4.1% below FC Nov-26"


def test_actuals_miss_lands_on_the_regions_new_business_drivers_when_the_regions_are_known():
    items = attention.actuals_miss(check(959.0, 1000.0), ["APAC", "EMEA", "LATAM"])
    assert items[0].target == {"page": "drivers", "tab": "revenue", "region": 1, "field": "newbiz"}  # EMEA is the second region


def test_actuals_miss_stays_quiet_inside_three_percent_and_without_a_version():
    assert attention.actuals_miss(check(971.0, 1000.0)) == []  # 2.9% below
    assert attention.actuals_miss(None) == []
    above = attention.actuals_miss(check(1050.0, 1000.0))
    assert "above" in above[0].text


# ----------------------------------------------------------------------------- 2. anomaly


def test_anomaly_lists_the_months_outside_the_band_and_opens_the_first_one_in_the_pl():
    i = inputs()
    revenue = i.results["base"].revenue
    stat = list(revenue)
    stat[2] = revenue[2] * 1.2  # month 2 and month 5 are far from the statistical forecast
    stat[5] = revenue[5] * 0.8
    items = attention.anomaly(i.results["base"], i.months, model_run(stat))
    assert len(items) == 1
    item = items[0]
    assert item.severity == "amber"
    assert item.target == {"page": "pl", "scenario": "base", "row": "rev", "month": 2}
    assert f"({attention.month_label(i.months[2])}, {attention.month_label(i.months[5])})" in item.text
    assert item.text.startswith("2 forecast months are outside")


def test_anomaly_needs_a_baseline_and_a_month_outside_the_band():
    i = inputs()
    assert attention.anomaly(i.results["base"], i.months, None) == []
    assert attention.anomaly(i.results["base"], i.months, model_run(i.results["base"].revenue)) == []
    single = list(i.results["base"].revenue)
    single[7] *= 1.5
    assert attention.anomaly(i.results["base"], i.months, model_run(single))[0].text.startswith("1 forecast month is outside")


# ----------------------------------------------------------------------------- 3. covenant breach


def strict_settings(**kw):
    _, settings = fixture_history()
    cov = CovenantSettings({}, None, kw.get("liquidity", 1e12), 3.0)
    return replace(settings, covenants=cov)


def test_covenant_breach_is_red_per_scenario_and_opens_cash_with_that_scenario():
    items = attention.covenant_breach(inputs(settings=strict_settings()).results)
    assert [i.id for i in items] == ["cov-base", "cov-up", "cov-down"]
    assert all(i.severity == "red" for i in items)
    assert items[2].target == {"page": "cash", "scenario": "down"}
    assert "Downside scenario breaks a covenant at the" in items[2].text and "minimum liquidity" in items[2].text


def test_covenant_breach_on_ltm_ebitda_names_the_limit():
    _, settings = fixture_history()
    settings = replace(settings, covenants=CovenantSettings({date(2026, 12, 31): 9e9}, 9e9, 0.0, 3.0))
    items = attention.covenant_breach(inputs(settings=settings).results)
    assert items and all("EBITDA last 12 months" in i.text and "limit €9,000.00M" in i.text for i in items)


def test_no_covenant_item_when_every_test_passes():
    assert attention.covenant_breach(inputs().results) == []


# ----------------------------------------------------------------------------- 4. unusual driver


def drivers_with(region: int, **fields) -> Drivers:
    d = base_drivers()
    for k, v in fields.items():
        setattr(d.regions[region], k, v)
    return d


def test_a_retention_rate_far_from_its_default_needs_a_comment():
    d = drivers_with(1, churnA=base_drivers().regions[1].churnA * 1.4)
    i = inputs(drivers=d)
    items = attention.unusual_drivers(d, i.defaults, i.dims)
    assert [x.id for x in items] == ["drv-1-churnA"]
    assert items[0].target == {"page": "drivers", "tab": "revenue", "region": 1, "scenario": "base", "field": "churnA"}
    assert f"40% above the last 12 months ({i.defaults.regions[1].churnA:.1f}%), with no comment" in items[0].text


def test_a_scenario_with_its_own_drivers_is_compared_with_its_unchanged_preset():
    i = inputs()
    untouched = apply_preset(i.defaults, "down")  # churn x 1.6: far from the last 12 months, but it is the preset itself
    assert build_items(inputs(overrides={"down": untouched})) == build_items(i)
    changed = untouched.model_copy(deep=True)
    changed.regions[0].churnA *= 1.5
    notes = [x for x in build_items(inputs(overrides={"down": changed})) if x.id.startswith("drv-")]
    assert [x.id for x in notes] == ["drv-down-0-churnA"]
    assert notes[0].target == {"page": "drivers", "tab": "revenue", "region": 0, "scenario": "down", "field": "churnA"}
    reference = f"50% above the unchanged Downside preset ({untouched.regions[0].churnA:.1f}%)"
    assert notes[0].text.startswith("Downside: ") and reference in notes[0].text
    changed.regions[0].note = "A large renewal is at risk."
    assert not [x for x in build_items(inputs(overrides={"down": changed})) if x.id.startswith("drv-")]


def test_a_comment_on_the_region_silences_the_driver_note_and_small_changes_never_fire():
    base = base_drivers()
    commented = drivers_with(1, churnA=base.regions[1].churnA * 1.4, note="Renewal terms changed")
    assert attention.unusual_drivers(commented, base, inputs().dims) == []
    small = drivers_with(0, expA=base.regions[0].expA * 1.2)  # 20% is inside the 25% limit
    assert attention.unusual_drivers(small, base, inputs().dims) == []
    below = drivers_with(2, contrA=base.regions[2].contrA * 0.5)
    assert "below" in attention.unusual_drivers(below, base, inputs().dims)[0].text


# ----------------------------------------------------------------------------- 5. statistics gap


def test_statistics_gap_above_three_percent_links_to_the_baseline():
    i = inputs()
    revenue = i.results["base"].revenue
    stat = [v / 1.05 for v in revenue]  # drivers are 5% above the statistics
    items = attention.statistics_gap(i.results["base"], model_run(stat))
    assert len(items) == 1 and items[0].target == {"page": "baseline"}
    assert items[0].text == "Driver-based revenue is +5.0% vs the statistical forecast"
    below = attention.statistics_gap(i.results["base"], model_run([v * 1.05 for v in revenue]))
    assert "−4.8%" in below[0].text


def test_statistics_gap_lands_on_the_revenue_series_furthest_from_its_drivers():
    i = inputs()
    base = i.results["base"]
    usage, services = sum(base.operating.pl["4020"]), sum(base.operating.pl["4030"])
    # usage agrees to the euro; services statistics are half of what the drivers give: the gap is all in services
    stat = [v / 1.05 for v in base.revenue]
    model = model_run(stat)
    model = ModelRunSummary(**{**model.__dict__, "series_statistics": {"4020:All regions": usage, "4030:All regions": services / 2}})
    items = attention.statistics_gap(base, model, i.dims)
    assert items[0].target == {"page": "baseline", "series": "4030:All regions"}
    flipped = ModelRunSummary(**{**model.__dict__, "series_statistics": {"4020:All regions": usage * 3, "4030:All regions": services}})
    assert attention.statistics_gap(base, flipped, i.dims)[0].target["series"] == "4020:All regions"
    assert attention.statistics_gap(base, model)[0].target == {"page": "baseline"}  # without the dimensions: the page, no series


def test_statistics_gap_stays_quiet_inside_three_percent_or_without_a_baseline():
    i = inputs()
    close = [v / 1.02 for v in i.results["base"].revenue]
    assert attention.statistics_gap(i.results["base"], model_run(close)) == []
    assert attention.statistics_gap(i.results["base"], None) == []


# ----------------------------------------------------------------------------- 6. overlap


def test_two_active_adjustments_on_the_same_account_and_month_overlap():
    i = inputs()
    adjustments = [adjustment(id=1, months=[3, 4]), adjustment(id=2, months=[4, 5], amount=500), adjustment(id=3, acc="6220", months=[4])]
    items = attention.overlaps(adjustments, i.accounts, i.months)
    assert [x.id for x in items] == ["ov-6040-4"]  # only month 4 is shared, and 6220 is another account
    assert items[0].target == {"page": "adjust", "acc": "6040", "at": 4}
    assert f"in {attention.month_label(i.months[4])}" in items[0].text and "6040 " in items[0].text


def test_an_adjustment_that_is_switched_off_overlaps_nothing():
    i = inputs()
    assert attention.overlaps([adjustment(id=1), adjustment(id=2, on=False)], i.accounts, i.months) == []


# ----------------------------------------------------------------------------- 7. baseline fallback


def test_baseline_fallback_is_information_and_links_to_the_baseline():
    items = attention.baseline_fallback(model_run([1.0] * 12, fallback=3))
    assert len(items) == 1 and items[0].severity == "info" and items[0].target == {"page": "baseline"}
    assert items[0].text == "ARIMA could not fit 3 of 14 series. Exponential smoothing was used for them."
    assert attention.baseline_fallback(model_run([1.0] * 12, fallback=0)) == []
    assert attention.baseline_fallback(None) == []


# ----------------------------------------------------------------------------- all seven together, order, acknowledgement


def everything() -> AttentionInput:
    d = drivers_with(1, churnA=base_drivers().regions[1].churnA * 1.4)
    i = inputs(drivers=d, settings=strict_settings(), adjustments=[adjustment(id=1), adjustment(id=2, amount=5)])
    revenue = i.results["base"].revenue
    stat = [v / 1.05 for v in revenue]
    stat[1] = revenue[1] * 3
    i.actuals_check = check(959.0, 1000.0)
    i.model = model_run(stat, fallback=3)
    return i


def test_all_seven_rule_types_fire_and_come_out_red_then_amber_then_info():
    items = build_items(everything())
    kinds = {x.id.split("-")[0] for x in items}
    assert kinds == {"act", "anomaly", "cov", "drv", "gap", "ov", "fallback"}
    severities = [x.severity for x in items]
    assert severities == sorted(severities, key=["red", "amber", "info"].index)
    assert severities[0] == "red" and severities[-1] == "info"
    pages = {x.id.split("-")[0]: x.target["page"] for x in items}
    assert pages == {
        "act": "drivers",  # the region's new-business drivers
        "anomaly": "pl",
        "cov": "cash",
        "drv": "drivers",
        "gap": "baseline",
        "ov": "adjust",
        "fallback": "baseline",
    }


def test_every_text_is_plain_english_with_no_unfilled_placeholder():
    for item in build_items(everything()):
        assert item.text and "{" not in item.text and "None" not in item.text and not re.search(r"nan", item.text.lower())


def test_an_acknowledgement_needs_a_comment():
    assert AckIn(noteId="act-EMEA", text="EMEA missed", comment=" Seasonal deal slipped ").comment == "Seasonal deal slipped"
    with pytest.raises(ValidationError):
        AckIn(noteId="act-EMEA", text="EMEA missed", comment="   ")
    with pytest.raises(ValidationError):
        AckIn(noteId="act-EMEA", text="EMEA missed", comment="")
