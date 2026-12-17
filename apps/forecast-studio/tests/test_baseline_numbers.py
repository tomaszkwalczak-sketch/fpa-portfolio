"""The statistics library behind the baseline job, on series whose true pattern is known (no database).

These tests need the real library (statsforecast, statsmodels, pandas), so they run in CI on Python 3.12 (job `forecast-baseline-job`, the
Python of the image) and on the PC when the library can be loaded; elsewhere they are skipped. Numbers are compared with a stated
tolerance, never for equality, because the last digits of a fit can differ between Python 3.12 and 3.14 and between CPUs. The reference
numbers for FS-13 come from the Azure run (Python 3.12); tools/verify_model_run.py checks those.
"""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "jobs" / "baseline"))
import baselinelib as lib  # noqa: E402

try:
    import fitters
    import numpy as np
    import statsmodels.api  # noqa: F401
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    FITTER = fitters.StatsforecastFitter()
    LIBRARY_ERROR = None
except Exception as exc:  # the library is not installed, or this machine's application control refuses one of its files
    LIBRARY_ERROR = f"{type(exc).__name__}: {exc}"

pytestmark = pytest.mark.skipif(LIBRARY_ERROR is not None, reason=f"the statistics library cannot be loaded here ({LIBRARY_ERROR})")

TOLERANCE = 0.06  # the 12-month forecast (26 months of history) may differ from the true pattern by 6% on average on a clean series
BACKTEST_TOLERANCE = 0.10  # the backtest trains on only 20 months (less than two seasons), so the seasonal part is learned less well: 10%


def truth(t: int) -> float:
    """A trend with a yearly pattern of +-10%: what the methods must find."""
    return (1000 + 10 * t) * (1 + 0.1 * math.sin(2 * math.pi * t / 12))


def wiggle(t: int) -> float:
    return 4.0 * (((t * 7) % 5) - 2)  # small, fixed noise


def clean(n: int) -> list[float]:
    return [round(truth(t) + wiggle(t), 2) for t in range(n)]


def mean_abs_rel(a: list[float], b: list[float]) -> float:
    return sum(abs(x - y) / abs(y) for x, y in zip(a, b, strict=True)) / len(a)


@pytest.fixture(scope="module")
def result():
    return lib.run_series("test:series", clean(26), FITTER)


def test_every_method_finds_the_known_pattern_in_backtest_and_forecast(result):
    n = 26
    for m in result.methods:
        assert not m.fallback_used, (m.method, m.fallback_reason)
        if m.method == "SeasonalNaive":
            continue  # it copies last year, so on a rising trend it is a year behind by construction; checked exactly below
        assert mean_abs_rel(m.forecast, [truth(n + k) for k in range(12)]) < TOLERANCE, m.method
        assert mean_abs_rel(m.backtest, [truth(n - 6 + k) for k in range(6)]) < BACKTEST_TOLERANCE, m.method
        assert m.wape is not None and m.wape < BACKTEST_TOLERANCE * 100, m.method


def test_seasonal_naive_is_last_years_months_exactly(result):
    y = clean(26)
    sn = next(m for m in result.methods if m.method == "SeasonalNaive")
    assert sn.forecast == pytest.approx([y[14 + k] for k in range(12)], abs=0.01)
    assert sn.backtest == pytest.approx([y[8 + k] for k in range(6)], abs=0.01)  # trained on y[:20], so the same months as year ago


def test_exponential_smoothing_agrees_with_statsmodels_holt_winters():
    """An independent implementation of the same family: additive Holt-Winters on the same 26 months (tolerance 4% on average)."""
    y = clean(26)
    reference = ExponentialSmoothing(np.array(y), trend="add", seasonal="add", seasonal_periods=12).fit().forecast(12)
    ours = FITTER.fit("AutoETS", y, 12, band=False).point
    assert mean_abs_rel(ours, list(reference)) < 0.04


def test_the_ensemble_is_the_mean_of_three_and_the_best_method_is_selected(result):
    by = {m.method: m for m in result.methods}
    for k in range(12):
        assert by["Ensemble"].forecast[k] == pytest.approx(
            (by["AutoETS"].forecast[k] + by["AutoARIMA"].forecast[k] + by["Theta"].forecast[k]) / 3, abs=0.02
        )
    assert result.selected.wape == min(m.wape for m in result.methods)


def test_the_band_contains_the_forecast_and_is_not_narrower_at_the_end(result):
    for m in result.methods:
        assert all(lo <= f <= hi for lo, f, hi in zip(m.lo, m.forecast, m.hi, strict=True)), m.method
        if m.method in ("AutoETS", "AutoARIMA", "Theta"):
            assert (m.hi[-1] - m.lo[-1]) >= (m.hi[0] - m.lo[0]) - 1e-6, m.method


def test_the_seasonal_flag_is_read_from_the_fitted_model():
    assert FITTER.fit("SeasonalNaive", clean(26), 12, band=True).seasonal is True
    assert FITTER.fit("AutoETS", clean(26), 12, band=True).seasonal is True  # a +-10% yearly pattern: the model keeps a seasonal part
    trend_only = [round(1000 + 10 * t + wiggle(t), 2) for t in range(26)]
    assert FITTER.fit("AutoETS", trend_only, 12, band=True).seasonal is False  # no yearly pattern: it drops the seasonal part
    for method in lib.MODELS:
        assert isinstance(FITTER.fit(method, clean(26), 12, band=True).seasonal, bool)


def test_theta_reports_a_seasonal_part_exactly_when_it_used_one():
    """A December peak over 36 months passes the library's seasonality test; a flat series does not. The forecast must show the peak
    when the flag says so, which ties the stored flag to what the model did."""
    spike = [1000.0 + (400 if t % 12 == 11 else 0) + wiggle(t) for t in range(36)]
    with_peak = FITTER.fit("Theta", spike, 12, band=False)
    assert with_peak.seasonal is True
    assert with_peak.point[11] > 1.2 * with_peak.point[10]
    assert FITTER.fit("Theta", [1000.0 + wiggle(t) for t in range(36)], 12, band=False).seasonal is False


def test_two_runs_give_the_same_numbers():
    again = lib.run_series("test:series", clean(26), FITTER)
    first = lib.run_series("test:series", clean(26), FITTER)
    for a, b in zip(first.methods, again.methods, strict=True):
        assert a.forecast == b.forecast and a.backtest == b.backtest and a.wape == b.wape


def test_short_flat_and_zero_series_do_not_break_the_run():
    short = lib.run_series("s", clean(18), FITTER)  # the smallest history that works
    assert len(short.methods) == 5 and short.history_months == 18
    flat = lib.run_series("f", [5000.0] * 26, FITTER)
    assert all(m.forecast == pytest.approx([5000.0] * 12, abs=1.0) for m in flat.methods if not m.fallback_used)
    zero = lib.run_series("z", [0.0] * 26, FITTER)
    assert all(m.wape is None for m in zero.methods) and sum(m.is_selected for m in zero.methods) == 1
    assert all(v >= 0 for m in zero.methods for v in (*m.forecast, *m.lo, *m.hi))


def test_36_months_are_enough_for_every_method():
    long = lib.run_series("l", clean(36), FITTER)
    assert all(not m.fallback_used for m in long.methods)


def test_the_library_version_is_recorded():
    assert FITTER.version.startswith("statsforecast 2.")
