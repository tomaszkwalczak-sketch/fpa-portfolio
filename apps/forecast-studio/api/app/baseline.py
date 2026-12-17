"""The statistical baseline as the app reads it: the latest run in plan.ModelRun (FORECAST_STUDIO.md sections 3, 4.8 and 5.2).

The baseline job (apps/forecast-studio/jobs/baseline) writes 14 series x 5 methods, at the level of the drivers (4.10e1).
This module reads the newest run and answers the
questions of the Needs-attention rules, the anomaly dots and the History tab. Everything is plain numbers; the reading is separate
from the answering so the answering can be tested without a database.

A run is used only when it fits the data now: its as-of month is the database's as-of month and its 12 forecast months are the months of
the window. Otherwise (the monthly roll has moved the window and tonight's run has not happened yet) the baseline is "not available yet".
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, replace
from datetime import date, datetime

from .attention import ModelRunSummary

log = logging.getLogger("forecast-api")

METHOD_NAMES = {
    "AutoETS": "Exponential smoothing",
    "Ensemble": "Ensemble",
    "Theta": "Theta",
    "AutoARIMA": "ARIMA",
    "SeasonalNaive": "Same as last year",
}
METHOD_ORDER = tuple(METHOD_NAMES)
# The series are at the level of the drivers: subscription revenue by region, every other revenue and cost account company-wide.
# The same two constants are in the job (jobs/baseline/baselinelib.py); tests/test_baselinelib.py checks that they agree.
REGIONAL_ACCOUNTS = ("4010",)
ALL_REGIONS = "All regions"
HISTORY_SHOWN = 24  # months of history the chart shows
TILT_PCT = 0.5  # a bias smaller than this is "no clear tilt"


@dataclass(frozen=True)
class MethodRow:
    method: str
    is_selected: bool
    wape: float | None
    mase: float | None
    bias: float | None
    seasonal_used: bool
    fallback_used: bool
    fallback_method: str | None
    fallback_reason: str | None
    backtest_months: list[str]
    backtest_actual: list[float]
    backtest: list[float]
    months: list[str]
    forecast: list[float]
    lo: list[float]
    hi: list[float]


def series_key(account: str, region: str) -> str:
    """`<account code>:<region>` for an account with regional drivers, `<account code>:All regions` for a company-wide one."""
    return f"{account}:{region if account in REGIONAL_ACCOUNTS else ALL_REGIONS}"


@dataclass(frozen=True)
class SeriesRun:
    key: str  # "<account code>:<region>" or "<account code>:All regions"
    history_months: int
    methods: dict[str, MethodRow]

    @property
    def account(self) -> str:
        return self.key.split(":", 1)[0]

    @property
    def region(self) -> str:
        return self.key.split(":", 1)[1]

    def best(self) -> MethodRow:
        return next(m for m in self.methods.values() if m.is_selected)


@dataclass(frozen=True)
class ModelRunData:
    batch: str
    as_of: date
    run_at: datetime
    library: str
    series: dict[str, SeriesRun] = field(default_factory=dict)
    history_months: list[date] = field(default_factory=list)  # the actual month-ends behind the chart, oldest first
    history: dict[str, list[float]] = field(default_factory=dict)  # series key -> actuals of those months

    def chosen(self, key: str, choices: dict[str, str] | None = None) -> MethodRow:
        """The method used for a series: the draft's choice if it names a method of this run, else the most accurate."""
        run = self.series[key]
        wanted = (choices or {}).get(key)
        return run.methods[wanted] if wanted in run.methods else run.best()


@dataclass(frozen=True)
class StatRange:
    method: str  # what the page calls the method(s) behind the numbers
    forecast: float
    lo: float
    hi: float


# ----------------------------------------------------------------------------- reading


def load_model_run(conn, as_of: date, months: list[date]) -> ModelRunData | None:
    """The newest run, if it fits the window now; None if there is none, if it is stale, or if the table has not got V017's columns yet."""
    try:
        cursor = conn.cursor()
        row = cursor.execute(
            "SELECT TOP 1 CONVERT(NVARCHAR(36), RunBatchId) FROM [plan].[ModelRun] WHERE RunBatchId IS NOT NULL ORDER BY RunAtUtc DESC, RunId DESC"  # noqa: E501
        ).fetchone()
        if row is None:
            return None
        rows = cursor.execute(
            "SELECT AsOfDate, SeriesKey, Method, IsSelected, WAPE, MASE, Bias, BacktestJson, ForecastJson, FallbackUsed, RunAtUtc, "
            "HistoryMonths, SeasonalUsed, FallbackMethod, FallbackReason, LibraryVersion FROM [plan].[ModelRun] WHERE RunBatchId = ? ORDER BY RunId",  # noqa: E501
            row[0],
        ).fetchall()
        data = build(row[0], [tuple(r) for r in rows], as_of, months)
        if data is None:
            return None
        history_months, history = load_history(conn, as_of)
    except Exception as exc:  # the table or the V017 columns are not there yet (the API can be deployed before the migration)
        log.warning("the baseline run could not be read: %s: %s", type(exc).__name__, exc)
        return None
    return replace(data, history_months=history_months, history=history)


def load_history(conn, as_of: date) -> tuple[list[date], dict[str, list[float]]]:
    """The last 24 actual months of every series (at the level of the drivers, as in the job); a month without a row counts as 0."""
    cursor = conn.cursor()
    months = [
        r[0]
        for r in cursor.execute(
            "SELECT TOP (?) [Date] FROM [demo].[Date] WHERE IsMonthEnd = 1 AND [Date] <= ? "
            "AND DateKey >= (SELECT MIN(DateKey) FROM [demo].[Financials] WHERE ScenarioKey = 1) ORDER BY [Date] DESC",
            HISTORY_SHOWN,
            as_of,
        ).fetchall()
    ][::-1]
    position = {d.year * 10000 + d.month * 100 + d.day: i for i, d in enumerate(months)}
    history: dict[str, list[float]] = {}
    for code, region, date_key, amount in cursor.execute(
        "SELECT a.AccountCode, r.Region, f.DateKey, SUM(f.Amount) FROM [demo].[Financials] f "
        "JOIN [demo].[Account] a ON a.AccountKey = f.AccountKey JOIN [demo].[Region] r ON r.RegionKey = f.RegionKey "
        "WHERE f.ScenarioKey = 1 AND f.DateKey BETWEEN ? AND ? AND (a.IsRevenue = 1 OR a.CostType = N'Non-Payroll') "
        "GROUP BY a.AccountCode, r.Region, f.DateKey",
        min(position),
        max(position),
    ).fetchall():
        if date_key in position:
            history.setdefault(series_key(code, region), [0.0] * len(months))[position[date_key]] += float(amount or 0)
    return months, history


def build(batch: str, rows: list[tuple], as_of: date, months: list[date]) -> ModelRunData | None:
    if not rows:
        return None
    wanted = [d.isoformat() for d in months]
    grouped: dict[str, dict[str, MethodRow]] = {}
    history: dict[str, int] = {}
    run_at, library = rows[0][10], rows[0][15] or ""
    for asof, key, method, selected, wape, mase, bias, back, fore, fb_used, _at, hist, seasonal, fb_method, fb_reason, _lib in rows:
        if asof != as_of:
            return None  # a run for another as-of month: not the window the pages show
        b, f = json.loads(back or "{}"), json.loads(fore or "{}")
        if f.get("months") != wanted:
            return None
        grouped.setdefault(key, {})[method] = MethodRow(
            method=method,
            is_selected=bool(selected),
            wape=None if wape is None else float(wape),
            mase=None if mase is None else float(mase),
            bias=None if bias is None else float(bias),
            seasonal_used=bool(seasonal),
            fallback_used=bool(fb_used),
            fallback_method=fb_method,
            fallback_reason=fb_reason,
            backtest_months=list(b.get("months", [])),
            backtest_actual=[float(v) for v in b.get("actual", [])],
            backtest=[float(v) for v in b.get("forecast", [])],
            months=list(f["months"]),
            forecast=[float(v) for v in f["forecast"]],
            lo=[float(v) for v in f["lo80"]],
            hi=[float(v) for v in f["hi80"]],
        )
        history[key] = int(hist or 0)
    series = {key: SeriesRun(key, history[key], {m: methods[m] for m in METHOD_ORDER if m in methods}) for key, methods in grouped.items()}
    if any(not any(m.is_selected for m in s.methods.values()) for s in series.values()):
        return None
    return ModelRunData(batch, as_of, run_at, library, series)


# ----------------------------------------------------------------------------- answering


def account_series(data: ModelRunData, account: str) -> list[str]:
    return [k for k, s in data.series.items() if s.account == account]


def account_range(data: ModelRunData, account: str, month: int, choices: dict[str, str] | None = None) -> StatRange | None:
    """The statistical forecast and 80% range of one account in one forecast month: the sum over its regions of the chosen methods.
    The range of a total is the sum of the ranges (the regions' errors tend to move together, so this is deliberately wide)."""
    keys = account_series(data, account)
    if not keys:
        return None
    rows = [data.chosen(k, choices) for k in keys]
    names = {r.method for r in rows}
    name = METHOD_NAMES[next(iter(names))] if len(names) == 1 else "the most accurate method of each region"
    return StatRange(name, sum(r.forecast[month] for r in rows), sum(r.lo[month] for r in rows), sum(r.hi[month] for r in rows))


def revenue_total(
    data: ModelRunData, revenue_accounts: list[str], choices: dict[str, str] | None = None
) -> tuple[list[float], list[float], list[float]]:
    """Statistical revenue for the 12 forecast months, with the 80% band: the sum of the chosen methods of every revenue series."""
    keys = [k for a in revenue_accounts for k in account_series(data, a)]
    rows = [data.chosen(k, choices) for k in keys]
    n = 12
    return (
        [sum(r.forecast[m] for r in rows) for m in range(n)],
        [sum(r.lo[m] for r in rows) for m in range(n)],
        [sum(r.hi[m] for r in rows) for m in range(n)],
    )


def summary(data: ModelRunData | None, revenue_accounts: list[str], choices: dict[str, str] | None = None) -> ModelRunSummary | None:
    """What the three statistical Needs-attention rules need (attention.py)."""
    if data is None or not revenue_accounts:
        return None
    forecast, lo, hi = revenue_total(data, revenue_accounts, choices)
    counts: dict[str, int] = {}
    replacement: dict[str, dict[str, int]] = {}
    for run in data.series.values():
        for m in run.methods.values():
            if m.fallback_used:
                counts[m.method] = counts.get(m.method, 0) + 1
                replacement.setdefault(m.method, {})[m.fallback_method or ""] = (
                    replacement.setdefault(m.method, {}).get(m.fallback_method or "", 0) + 1
                )
    if counts:
        worst = max(counts, key=lambda k: (counts[k], -METHOD_ORDER.index(k)))
        used = max(replacement[worst], key=lambda k: replacement[worst][k])
        primary, fallback, n = METHOD_NAMES[worst], METHOD_NAMES.get(used, used), counts[worst]
    else:
        primary, fallback, n = "", "", 0
    stat = {k: sum(data.chosen(k, choices).forecast) for a in revenue_accounts for k in account_series(data, a)}
    return ModelRunSummary(forecast, lo, hi, len(data.series), n, primary, fallback, stat)


def tilt(bias: float | None) -> str:
    if bias is None or abs(bias) < TILT_PCT:
        return "no clear tilt"
    return "tends to forecast too high" if bias > 0 else "tends to forecast too low"
