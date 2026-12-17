"""The real fitter of the baseline job: statsforecast (Nixtla), one series and one method per call.

One call per series and method (not one call for all series) so that a method that fails on one series is caught on its own and replaced
by its fallback; the whole job still takes seconds because every fit is small (at most 36 monthly values).
The calendar does not matter to these methods, only the order and the 12-month season, so the dates handed to the library are a plain
run of month-ends.
"""

from __future__ import annotations

import warnings
from importlib import metadata

import baselinelib as lib

warnings.filterwarnings("ignore")  # the library warns about short series; the reason is stored per row instead

START = "2000-01-31"


class StatsforecastFitter:
    def __init__(self) -> None:
        import pandas as pd
        from statsforecast import StatsForecast
        from statsforecast import models as m

        self._pd, self._sf = pd, StatsForecast
        self._models = {
            "AutoETS": lambda: m.AutoETS(season_length=lib.SEASON),
            "AutoARIMA": lambda: m.AutoARIMA(season_length=lib.SEASON),
            "Theta": lambda: m.Theta(season_length=lib.SEASON),
            "SeasonalNaive": lambda: m.SeasonalNaive(season_length=lib.SEASON),
        }
        self.version = f"statsforecast {metadata.version('statsforecast')}"

    def fit(self, method: str, y: list[float], horizon: int, band: bool) -> lib.Fit:
        pd = self._pd
        frame = pd.DataFrame({"unique_id": "s", "ds": pd.date_range(START, periods=len(y), freq="ME"), "y": [float(v) for v in y]})
        model = self._models[method]()
        engine = self._sf(models=[model], freq="ME", n_jobs=1)
        engine.fit(frame)
        out = engine.predict(h=horizon, level=[lib.LEVEL] if band else None)
        name = str(model)  # the column carries the model's alias
        column = (
            name
            if name in out.columns
            else next(c for c in out.columns if c not in ("unique_id", "ds") and "-lo-" not in c and "-hi-" not in c)
        )
        point = [float(v) for v in out[column]]
        lo = [float(v) for v in out[f"{column}-lo-{lib.LEVEL}"]] if band else None
        hi = [float(v) for v in out[f"{column}-hi-{lib.LEVEL}"]] if band else None
        return lib.Fit(point, lo, hi, seasonal=self._seasonal(method, engine))

    @staticmethod
    def _seasonal(method: str, engine) -> bool:
        """Did the fitted model keep a yearly seasonal component? (Read from the fitted model, never assumed.)"""
        if method == "SeasonalNaive":
            return True
        fitted = engine.fitted_[0, 0].model_
        if method == "AutoETS":
            return str(fitted.get("method", "")).rstrip(")").split(",")[-1].strip() in ("A", "M")
        if method == "AutoARIMA":
            arma = list(fitted.get("arma", []))  # (p, q, P, Q, period, d, D)
            return len(arma) >= 7 and arma[4] > 1 and (arma[2] + arma[3] + arma[6]) > 0
        if method == "Theta":
            return bool(fitted.get("decompose", False))  # set only when the library's seasonality test passed (needs 24 months)
        return False
