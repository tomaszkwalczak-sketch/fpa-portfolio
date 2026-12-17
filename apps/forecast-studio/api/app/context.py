"""The engine's inputs, read from the database once and kept for a few minutes.

`/calculate` must answer in well under 300 ms, so the history (actuals, settings, default drivers) is not read on every request.
It is reloaded every 10 minutes, so a monthly roll-forward is picked up without a restart. If a reload fails the last good copy
keeps serving (and the failure is logged); only a failure with nothing cached becomes a 503.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass

from engine.drivers import Drivers
from engine.state import EngineSettings, HistoryState

from . import baseline as baseline_data
from . import db
from .defaults import default_drivers
from .errors import DataUnavailable
from .history import Actuals, build_history, engine_settings, load_actuals
from .series import ViewSeries, load_series

log = logging.getLogger("forecast-api")
TTL_SECONDS = float(os.environ.get("CONTEXT_TTL_SECONDS", 600))  # the browser test shortens it, to see a baseline run it has just stored


@dataclass(frozen=True)
class Context:
    actuals: Actuals
    history: HistoryState
    settings: EngineSettings
    defaults: Drivers
    series: ViewSeries
    baseline: baseline_data.ModelRunData | None = None  # the latest baseline run, None until the job has run for this as-of month

    @property
    def revenue_accounts(self) -> list[str]:
        return [a.code for a in self.history.dims.accounts if a.kind == "rev"]


_lock = threading.Lock()
_cached: tuple[float, Context] | None = None


def load() -> Context:
    with db.connection() as conn:
        actuals = load_actuals(conn)
        series = load_series(conn, actuals)
        history = build_history(actuals)
        run = baseline_data.load_model_run(conn, actuals.as_of, list(history.months))
    return Context(actuals, history, engine_settings(actuals), default_drivers(actuals), series, run)


def get() -> Context:
    global _cached
    with _lock:  # one reader at a time: a burst of requests after a restart reads the database once
        now = time.monotonic()
        if _cached and now - _cached[0] < TTL_SECONDS:
            return _cached[1]
        try:
            ctx = load()
        except Exception as exc:
            if _cached:
                log.error("reloading the history failed, serving the previous copy: %s: %s", type(exc).__name__, exc)
                return _cached[1]
            raise DataUnavailable from exc
        _cached = (now, ctx)
        return ctx


def reset() -> None:
    global _cached
    with _lock:
        _cached = None
