"""Baseline job logic, with a fake fitter (no statistics library, no database): metrics, fallback chain, ensemble, selection, hashing.

The hand calculations in the docstrings are the independent reference: every expected number is worked out here by hand, not by calling
the code under test.
"""

import json
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "jobs" / "baseline"))
import baselinelib as lib  # noqa: E402

# ----------------------------------------------------------------------------- metrics by hand


def test_wape_bias_mase_by_hand():
    actual = [100.0, 100.0, 100.0, 100.0, 100.0, 100.0]
    forecast = [110.0, 90.0, 100.0, 120.0, 100.0, 100.0]
    # misses 10+10+0+20+0+0 = 40 of 600 -> 6.6667%; forecast total 620 vs 600 -> +3.3333%
    assert lib.wape(actual, forecast) == pytest.approx(40 / 600 * 100)
    assert lib.bias(actual, forecast) == pytest.approx(20 / 600 * 100)
    # naive = last training month (80) repeated: 6 x 20 = 120 of error; the method's error is 40 -> 0.3333x ("66.7% smaller")
    assert lib.mase(actual, forecast, 80.0) == pytest.approx(40 / 120)


def test_metrics_with_nothing_to_divide_by_are_none():
    assert lib.wape([0.0] * 6, [1.0] * 6) is None
    assert lib.bias([0.0] * 6, [1.0] * 6) is None
    assert lib.mase([5.0] * 6, [4.0] * 6, 5.0) is None  # the naive benchmark is perfect: no ratio


def test_bias_sign_means_too_high_when_positive():
    assert lib.bias([100.0, 100.0], [110.0, 110.0]) > 0
    assert lib.bias([100.0, 100.0], [90.0, 90.0]) < 0


# ----------------------------------------------------------------------------- fake fitter


class Fake:
    """Seasonal naive for real (so the expected numbers are easy), everything else a constant offset; failures can be forced."""

    version = "fake 1.0"

    def __init__(self, fail=(), nan=(), seasonal=("AutoETS",)):
        self.fail, self.nan, self.seasonal = set(fail), set(nan), set(seasonal)
        self.calls: list[tuple[str, int, bool]] = []

    def fit(self, method, y, horizon, band):
        self.calls.append((method, len(y), band))
        if method in self.fail:
            raise ValueError(f"{method} did not converge\nsecond line")
        offset = {"AutoETS": 1.0, "AutoARIMA": 2.0, "Theta": 3.0, "SeasonalNaive": 0.0}[method]
        base = [y[len(y) - lib.SEASON + (k % lib.SEASON)] for k in range(horizon)]
        point = [b + offset for b in base]
        if method in self.nan:
            point[0] = float("nan")
        lo = [p - 5 - k for k, p in enumerate(point)] if band else None
        hi = [p + 5 + k for k, p in enumerate(point)] if band else None
        return lib.Fit(point, lo, hi, seasonal=method in self.seasonal or method == "SeasonalNaive")


def series(n=26, level=100.0):
    return [level + (i % 12) for i in range(n)]


def test_five_methods_in_page_order_with_one_selected():
    result = lib.run_series("4010:EMEA", series(), Fake())
    assert [m.method for m in result.methods] == ["AutoETS", "Ensemble", "Theta", "AutoARIMA", "SeasonalNaive"]
    assert sum(m.is_selected for m in result.methods) == 1
    assert result.history_months == 26
    for m in result.methods:
        assert len(m.backtest) == 6 and len(m.forecast) == 12 and len(m.lo) == 12 and len(m.hi) == 12
        assert all(lo <= f <= hi for lo, f, hi in zip(m.lo, m.forecast, m.hi, strict=True))


def test_backtest_hides_the_last_six_months_and_forecast_uses_all():
    fake = Fake()
    lib.run_series("s", series(26), fake)
    assert ("SeasonalNaive", 20, False) in fake.calls  # backtest trains on 26 - 6
    assert ("SeasonalNaive", 26, True) in fake.calls  # final fit on everything, with the band


def test_numbers_by_hand_for_the_seasonal_naive_row():
    y = series(26)  # y[i] = 100 + i % 12
    r = lib.run_series("s", y, Fake())
    sn = next(m for m in r.methods if m.method == "SeasonalNaive")
    # backtest: train = first 20 months; the 6 forecast months repeat months 8..13 of the train = 100 + (8..13 % 12) = 108,109,110,111,100,101  # noqa: E501
    assert sn.backtest == [108.0, 109.0, 110.0, 111.0, 100.0, 101.0]
    # actual test months are y[20:26] = 100 + (20..25 % 12) = 108,109,110,111,100,101: a perfect hit
    assert sn.wape == 0.0 and sn.bias == 0.0 and sn.mase == 0.0
    # final forecast repeats the last 12 months (y[14:26])
    assert sn.forecast == [y[14 + k] for k in range(12)]


def test_ensemble_is_the_mean_of_three_and_its_band_the_mean_of_three_bands():
    r = lib.run_series("s", series(), Fake())
    by = {m.method: m for m in r.methods}
    for k in range(12):
        parts = [by[n] for n in ("AutoETS", "AutoARIMA", "Theta")]
        assert by["Ensemble"].forecast[k] == pytest.approx(sum(p.forecast[k] for p in parts) / 3, abs=0.01)
        assert by["Ensemble"].lo[k] == pytest.approx(sum(p.lo[k] for p in parts) / 3, abs=0.01)
        assert by["Ensemble"].hi[k] == pytest.approx(sum(p.hi[k] for p in parts) / 3, abs=0.01)
    assert not by["Ensemble"].fallback_used


def test_selected_is_the_lowest_wape():
    r = lib.run_series("s", series(), Fake())
    best = min(m.wape for m in r.methods)
    assert r.selected.wape == best


def test_a_method_that_raises_falls_back_and_says_why():
    r = lib.run_series("s", series(), Fake(fail={"AutoARIMA"}))
    arima = next(m for m in r.methods if m.method == "AutoARIMA")
    assert arima.fallback_used and arima.fallback_method == "AutoETS"
    assert arima.fallback_reason == "AutoARIMA: AutoARIMA did not converge"  # first line only
    eta = next(m for m in r.methods if m.method == "AutoETS")
    # the row IS the fallback method from end to end: same numbers as AutoETS
    assert arima.backtest == eta.backtest and arima.forecast == eta.forecast
    assert not eta.fallback_used


def test_a_method_that_returns_nan_falls_back():
    r = lib.run_series("s", series(), Fake(nan={"Theta"}))
    theta = next(m for m in r.methods if m.method == "Theta")
    assert theta.fallback_used and "missing or infinite" in theta.fallback_reason


def test_chain_goes_on_to_seasonal_naive_and_stops_when_nothing_fits():
    r = lib.run_series("s", series(), Fake(fail={"AutoARIMA", "AutoETS"}))
    arima = next(m for m in r.methods if m.method == "AutoARIMA")
    assert arima.fallback_method == "SeasonalNaive"
    with pytest.raises(lib.FitError):
        lib.run_series("s", series(), Fake(fail={"AutoETS", "SeasonalNaive"}))


def test_a_band_that_does_not_contain_the_forecast_is_a_failure():
    class Bad(Fake):
        def fit(self, method, y, horizon, band):
            f = super().fit(method, y, horizon, band)
            if method == "AutoETS" and band:
                return lib.Fit(f.point, [p + 1 for p in f.point], [p + 2 for p in f.point])
            return f

    r = lib.run_series("s", series(), Bad())
    eta = next(m for m in r.methods if m.method == "AutoETS")
    assert eta.fallback_used and eta.fallback_method == "SeasonalNaive"
    assert "does not contain" in eta.fallback_reason


def test_negative_forecasts_are_clamped_to_zero():
    class Neg(Fake):
        def fit(self, method, y, horizon, band):
            f = super().fit(method, y, horizon, band)
            return lib.Fit([-5.0] * horizon, [-9.0] * horizon if band else None, [-1.0] * horizon if band else None, f.seasonal)

    r = lib.run_series("s", series(), Neg())
    assert all(v == 0.0 for m in r.methods for v in (*m.forecast, *m.lo, *m.hi, *m.backtest))


def test_too_short_a_series_is_refused_with_a_reason():
    with pytest.raises(lib.FitError, match="only 17 months"):
        lib.run_series("4010:EMEA", series(17), Fake())
    lib.run_series("4010:EMEA", series(18), Fake())  # 18 = 6 test + 12 training: the smallest that works


def test_fit_report_counts_seasonal_and_fallback_per_method():
    results = [lib.run_series(f"s{i}", series(), Fake(fail={"AutoARIMA"} if i < 2 else ())) for i in range(3)]
    report = lib.fit_report(results)
    # the two fallback rows ARE AutoETS (a seasonal fit in the fake), so they count as seasonal
    assert report["AutoARIMA"] == {"series": 3, "seasonal": 2, "fallback": 2}
    assert report["AutoETS"] == {"series": 3, "seasonal": 3, "fallback": 0}
    assert report["SeasonalNaive"]["seasonal"] == 3


def test_stored_json_shapes():
    r = lib.run_series("s", series(), Fake())
    m = r.selected
    months = [date(2027, i, 28) for i in range(1, 13)]
    f = json.loads(lib.forecast_json(months, m))
    assert list(f) == ["months", "forecast", "lo80", "hi80"] and len(f["months"]) == 12
    b = json.loads(lib.backtest_json(months[:6], r.actual_test, m.backtest))
    assert list(b) == ["months", "actual", "forecast"] and len(b["actual"]) == 6


# ----------------------------------------------------------------------------- the skip-if-unchanged hash


def test_input_hash_changes_with_any_input_and_not_without():
    months = [date(2026, 11, 30)]
    s = {"a": [1.0, 2.0], "b": [3.0, 4.0]}
    h = lib.input_hash(date(2026, 11, 30), months, s, "lib 1")
    assert h == lib.input_hash(date(2026, 11, 30), months, {"b": [3.0, 4.0], "a": [1.0, 2.0]}, "lib 1")  # order of keys does not matter
    assert h != lib.input_hash(date(2026, 11, 30), months, {"a": [1.0, 2.0], "b": [3.0, 4.01]}, "lib 1")
    assert h != lib.input_hash(date(2026, 11, 30), months, s, "lib 2")
    assert h != lib.input_hash(date(2026, 10, 31), months, s, "lib 1")
    assert len(h) == 64


def test_series_keys_follow_the_drivers_and_the_job_and_the_app_agree():
    # subscription revenue is fitted per region; every other account is fitted company-wide
    assert lib.series_key("4010", "EMEA") == "4010:EMEA"
    assert lib.series_key("4020", "EMEA") == "4020:All regions"
    assert lib.series_key("6200", "APAC") == "6200:All regions"
    assert lib.series_key("4020", "EMEA") == lib.series_key("4020", "APAC")  # the regions of a company-wide account share one key
