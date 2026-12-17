"""The logic of the baseline job, with no database and no statistics library (FORECAST_STUDIO.md sections 5.2 and 8).

Given one series (monthly actuals, oldest first) and a `Fitter` (the thing that really fits a method; see fitters.py), it makes the
5 methods' results: a 6-month blind backtest, a 12-month forecast with an 80% band, WAPE, MASE and bias, and the flags for a method that
could not fit and was replaced. Keeping it free of the statistics library makes every rule here testable with a fake fitter.

Two documented approximations (owner decision, 2026-12-07):
  * MASE here is the method's absolute error over the 6 test months divided by the absolute error of the Naive benchmark (the last
    training month repeated) over the same months. It is a ratio of two test-period errors, not the textbook MASE that scales by the
    in-sample one-step naive error. 0.38x means a 62% smaller error than repeating the last actual month.
  * The ensemble is the mean of AutoETS, AutoARIMA and Theta, and its 80% band is the mean of those three bands. That is a simple
    approximation, not a statistical interval of the ensemble.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

MODELS = ("AutoETS", "AutoARIMA", "Theta", "SeasonalNaive")  # fitted by the library
ENSEMBLE_PARTS = ("AutoETS", "AutoARIMA", "Theta")
METHODS = ("AutoETS", "Ensemble", "Theta", "AutoARIMA", "SeasonalNaive")  # order of the page (the mockup's order)
SEASON = 12
TEST_MONTHS = 6
HORIZON = 12
LEVEL = 80
MAX_HISTORY = 36  # months of history used at most (three yearly seasons)
MIN_HISTORY = TEST_MONTHS + SEASON  # a seasonal method needs a full season to train on, after the test months are hidden
FULL_HISTORY = 24  # below this a series is tagged "short history" on the page
CONFIG_VERSION = 3  # bump when a rule changes the numbers or the stored flags, so the next run is not skipped as "unchanged"

# The level of detail of the series is the level of the drivers (milestone 4.10e1): the drivers have regions only for subscription
# revenue; usage and services revenue and every non-payroll cost account are company-wide. The app has the same two constants
# (api/app/baseline.py); tests/test_baselinelib.py checks that they agree.
REGIONAL_ACCOUNTS = ("4010",)
ALL_REGIONS = "All regions"


def series_key(account: str, region: str) -> str:
    """`<account code>:<region>` for an account with regional drivers, `<account code>:All regions` for a company-wide one."""
    return f"{account}:{region if account in REGIONAL_ACCOUNTS else ALL_REGIONS}"

# When a method cannot fit, the next one in its chain stands in (and the row says so).
FALLBACKS: dict[str, tuple[str, ...]] = {
    "AutoETS": ("SeasonalNaive",),
    "AutoARIMA": ("AutoETS", "SeasonalNaive"),
    "Theta": ("AutoETS", "SeasonalNaive"),
    "SeasonalNaive": (),
}


class FitError(Exception):
    """A method could not be fitted (the library raised, or its answer was not usable)."""


@dataclass(frozen=True)
class Fit:
    point: list[float]
    lo: list[float] | None = None  # 80% band, only when asked for
    hi: list[float] | None = None
    seasonal: bool = False  # the fitted model has a yearly (12-month) seasonal component


class Fitter(Protocol):
    def fit(self, method: str, y: list[float], horizon: int, band: bool) -> Fit: ...


@dataclass
class MethodResult:
    method: str
    backtest: list[float]
    forecast: list[float]
    lo: list[float]
    hi: list[float]
    seasonal_used: bool
    fallback_used: bool = False
    fallback_method: str | None = None
    fallback_reason: str | None = None
    wape: float | None = None
    mase: float | None = None
    bias: float | None = None
    is_selected: bool = False


@dataclass
class SeriesResult:
    key: str
    history_months: int
    actual_test: list[float]  # the 6 hidden months
    methods: list[MethodResult] = field(default_factory=list)

    @property
    def selected(self) -> MethodResult:
        return next(m for m in self.methods if m.is_selected)


# ----------------------------------------------------------------------------- metrics (plain arithmetic, on the rounded values)


def wape(actual: list[float], forecast: list[float]) -> float | None:
    """Total absolute miss as a percent of total actual. None when the actuals add up to zero."""
    total = sum(abs(a) for a in actual)
    return None if total == 0 else sum(abs(a - f) for a, f in zip(actual, forecast, strict=True)) / total * 100


def bias(actual: list[float], forecast: list[float]) -> float | None:
    """(forecast total - actual total) / actual total, in percent. Positive = tends to forecast too high."""
    total = sum(actual)
    return None if total == 0 else (sum(forecast) - total) / total * 100


def mase(actual: list[float], forecast: list[float], last_training_value: float) -> float | None:
    """Error of the method / error of the Naive benchmark (the last training month repeated), over the same test months."""
    naive_error = sum(abs(a - last_training_value) for a in actual)
    if naive_error == 0:
        return None
    return sum(abs(a - f) for a, f in zip(actual, forecast, strict=True)) / naive_error


# ----------------------------------------------------------------------------- fitting with fallback


def _r(values: list[float]) -> list[float]:
    return [round(max(0.0, float(v)), 2) for v in values]  # revenue and costs cannot be negative; cents are enough


def _check(fit: Fit, horizon: int, band: bool) -> None:
    if len(fit.point) != horizon or not all(math.isfinite(v) for v in fit.point):
        raise FitError("the forecast has missing or infinite values")
    if band:
        if fit.lo is None or fit.hi is None or len(fit.lo) != horizon or len(fit.hi) != horizon:
            raise FitError("the 80% band is missing")
        if not all(math.isfinite(v) for v in (*fit.lo, *fit.hi)):
            raise FitError("the 80% band has missing or infinite values")
        if any(lo > p + 1e-6 or hi < p - 1e-6 for lo, p, hi in zip(fit.lo, fit.point, fit.hi, strict=True)):
            raise FitError("the 80% band does not contain the forecast")


def fit_chain(fitter: Fitter, method: str, y: list[float], horizon: int, band: bool, start: int = 0) -> tuple[Fit, int, str | None]:
    """Fit `method`, or the next method of its chain if it cannot be fitted. Returns the fit, the position in the chain that worked (0 =
    the method itself) and the reason the earlier ones failed (None if none did). `start` skips the first links (used for the final fit
    after the backtest had already fallen back, so the row describes one method from end to end)."""
    chain = (method, *FALLBACKS[method])
    reasons: list[str] = []
    for position in range(start, len(chain)):
        name = chain[position]
        try:
            fit = fitter.fit(name, y, horizon, band)
            _check(fit, horizon, band)
        except Exception as exc:  # noqa: BLE001  (any failure of the library is a fit failure; the reason is stored)
            reasons.append(f"{name}: {str(exc).strip().splitlines()[0][:120] if str(exc).strip() else type(exc).__name__}")
            continue
        return fit, position, ("; ".join(reasons) if reasons else None)
    raise FitError(f"no method of the chain could be fitted ({'; '.join(reasons)})")


def run_series(key: str, y: list[float], fitter: Fitter) -> SeriesResult:
    """All five methods for one series. `y` is the monthly actuals, oldest first (at most MAX_HISTORY months)."""
    if len(y) < MIN_HISTORY:
        raise FitError(f"{key}: only {len(y)} months of history, at least {MIN_HISTORY} are needed")
    train, test = y[:-TEST_MONTHS], [round(float(v), 2) for v in y[-TEST_MONTHS:]]
    result = SeriesResult(key=key, history_months=len(y), actual_test=test)
    fitted: dict[str, MethodResult] = {}
    for method in MODELS:
        # The row must describe ONE method from end to end: if the final fit needs a fallback the backtest did not, the backtest is
        # redone with that fallback (the chain only moves forward, so this ends).
        position, reasons = 0, []
        while True:
            back, back_position, reason_back = fit_chain(fitter, method, train, TEST_MONTHS, band=False, start=position)
            final, final_position, reason_final = fit_chain(fitter, method, y, HORIZON, band=True, start=back_position)
            reasons += [r for r in (reason_back, reason_final) if r]
            if final_position == back_position:
                position = final_position
                break
            position = final_position
        reason_back, reason_final = ("; ".join(dict.fromkeys(reasons)) or None), None
        chain = (method, *FALLBACKS[method])
        fitted[method] = MethodResult(
            method=method,
            backtest=_r(back.point),
            forecast=_r(final.point),
            lo=_r(final.lo or []),
            hi=_r(final.hi or []),
            seasonal_used=final.seasonal,
            fallback_used=position > 0,
            fallback_method=chain[position] if position > 0 else None,
            fallback_reason=(reason_back or reason_final) if position > 0 else None,
        )
    parts = [fitted[m] for m in ENSEMBLE_PARTS]
    mean = lambda rows: [round(sum(col) / len(col), 2) for col in zip(*rows, strict=True)]  # noqa: E731
    fitted["Ensemble"] = MethodResult(
        method="Ensemble",
        backtest=mean([p.backtest for p in parts]),
        forecast=mean([p.forecast for p in parts]),
        lo=mean([p.lo for p in parts]),
        hi=mean([p.hi for p in parts]),
        seasonal_used=any(p.seasonal_used for p in parts),
    )
    last = float(train[-1])
    for m in fitted.values():
        m.wape = _round6(wape(test, m.backtest))
        m.mase = _round6(mase(test, m.backtest, last))
        m.bias = _round6(bias(test, m.backtest))
    result.methods = [fitted[name] for name in METHODS]
    best = min(result.methods, key=lambda m: (m.wape is None, m.wape if m.wape is not None else 0.0))
    best.is_selected = True
    return result


def _round6(value: float | None) -> float | None:
    return None if value is None else round(value, 6)


# ----------------------------------------------------------------------------- what is stored


def backtest_json(months: list[date], actual: list[float], forecast: list[float]) -> str:
    return json.dumps({"months": [d.isoformat() for d in months], "actual": actual, "forecast": forecast}, separators=(",", ":"))


def forecast_json(months: list[date], m: MethodResult) -> str:
    return json.dumps(
        {"months": [d.isoformat() for d in months], "forecast": m.forecast, "lo80": m.lo, "hi80": m.hi}, separators=(",", ":")
    )


def input_hash(as_of: date, months: list[date], series: dict[str, list[float]], library_version: str) -> str:
    """SHA-256 of everything that decides the numbers: the history, the rules (CONFIG_VERSION) and the library version."""
    payload = {
        "config": [CONFIG_VERSION, SEASON, TEST_MONTHS, HORIZON, LEVEL, MAX_HISTORY, list(METHODS)],
        "library": library_version,
        "as_of": as_of.isoformat(),
        "months": [d.isoformat() for d in months],
        "series": {k: [round(float(v), 2) for v in series[k]] for k in sorted(series)},
    }
    return hashlib.sha256(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------------- report on how the methods fitted


def fit_report(results: list[SeriesResult]) -> dict[str, dict[str, int]]:
    """Per method: series that used a yearly seasonal model, series that fell back, series in all."""
    out: dict[str, dict[str, int]] = {}
    for method in METHODS:
        rows = [m for r in results for m in r.methods if m.method == method]
        out[method] = {
            "series": len(rows),
            "seasonal": sum(1 for m in rows if m.seasonal_used),
            "fallback": sum(1 for m in rows if m.fallback_used),
        }
    return out
