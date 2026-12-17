"""Independent check of the numbers in plan.ModelRun (milestone 4.2a, FS-13). Read-only.

It does not use the baseline job's code or the statistics library. For a few series it reads the actuals straight from demo.Financials
(its own SQL) and recomputes, in plain Python, everything that can be recomputed exactly:
  * the history length and the 6 hidden test months equal what the database holds;
  * WAPE, bias and MASE of every method from the stored backtest and the actuals (the Naive benchmark is the last training month repeated);
  * the seasonal naive backtest and forecast (a pure copy of last year's months);
  * the ensemble is the mean of AutoETS, AutoARIMA and Theta (forecast, backtest and both band edges);
  * the selected method is the one with the lowest WAPE; the 80% band contains the forecast.
The exponential smoothing, ARIMA and Theta forecasts themselves cannot be recomputed by hand: they come from the library (checked by
tests/test_baseline_numbers.py against statsmodels).

Usage (from apps/forecast-studio/api, with FINANCEHUB_CONN set, or Azure through `az login`; no statistics library is needed)::

    python ../tools/verify_model_run.py                      # the default four series
    python ../tools/verify_model_run.py 4010:EMEA "6240:All regions"
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DEFAULT_SERIES = ("4010:EMEA", "4020:All regions", "5010:All regions", "6240:All regions")
ENSEMBLE = ("AutoETS", "AutoARIMA", "Theta")
METHODS = ("AutoETS", "Ensemble", "Theta", "AutoARIMA", "SeasonalNaive")
MAX_HISTORY = 36


@dataclass
class Check:
    series: str
    name: str
    ok: bool
    detail: str = ""


def _close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def actuals(conn, key: str, as_of: date, months: int) -> list[float]:
    """The last `months` monthly actuals of one series, straight from demo.Financials (revenue and non-payroll accounts, summed over
    products and departments), oldest first; months without a row count as 0."""
    code, region = key.split(":", 1)
    every_region = region == "All regions"  # company-wide series: all regions added up
    cursor = conn.cursor()
    dates = [
        r[0]
        for r in cursor.execute(
            "SELECT TOP (?) [Date] FROM [demo].[Date] WHERE IsMonthEnd = 1 AND [Date] <= ? ORDER BY [Date] DESC", months, as_of
        ).fetchall()
    ][::-1]
    keys = [d.year * 10000 + d.month * 100 + d.day for d in dates]
    amounts = {
        r[0]: float(r[1])
        for r in cursor.execute(
            "SELECT f.DateKey, SUM(f.Amount) FROM [demo].[Financials] f, [demo].[Account] a, [demo].[Region] r "
            "WHERE a.AccountKey = f.AccountKey AND r.RegionKey = f.RegionKey AND f.ScenarioKey = 1 AND a.AccountCode = ? "
            "AND (r.Region = ? OR ? = 1) "
            "AND f.DateKey BETWEEN ? AND ? GROUP BY f.DateKey",
            code,
            region,
            1 if every_region else 0,
            keys[0],
            keys[-1],
        ).fetchall()
    }
    return [amounts.get(k, 0.0) for k in keys]


def verify_series(conn, key: str, as_of: date, rows: dict[str, tuple]) -> list[Check]:
    """`rows`: method -> (IsSelected, WAPE, MASE, Bias, BacktestJson, ForecastJson, HistoryMonths) of the latest run."""
    out: list[Check] = []

    def add(name: str, ok: bool, detail: str = "") -> None:
        out.append(Check(key, name, bool(ok), detail))

    add("all 5 methods are there", set(rows) == set(METHODS), str(sorted(rows)))
    if set(rows) != set(METHODS):
        return out
    n = rows["AutoETS"][6]
    y = actuals(conn, key, as_of, min(n, MAX_HISTORY))
    add(
        "history length equals the months the database holds (at most 36)",
        n == min(len(y), MAX_HISTORY) and n >= 18,
        f"stored {n}, database {len(y)}",
    )
    train, test = y[:-6], y[-6:]
    backtest = {m: json.loads(rows[m][4]) for m in METHODS}
    forecast = {m: json.loads(rows[m][5]) for m in METHODS}
    add(
        "the 6 test months are the last 6 actual months",
        all(_close(a, b, 0.0051) for m in METHODS for a, b in zip(backtest[m]["actual"], test, strict=True)),
        f"{[round(v, 2) for v in test]}",
    )
    last = train[-1]
    for m in METHODS:
        f = backtest[m]["forecast"]
        total = sum(abs(a) for a in test)
        naive = sum(abs(a - last) for a in test)
        miss = sum(abs(a - b) for a, b in zip(test, f, strict=True))
        wape = None if total == 0 else miss / total * 100
        bias = None if sum(test) == 0 else (sum(f) - sum(test)) / sum(test) * 100
        mase = None if naive == 0 else miss / naive
        for label, mine, stored in (("WAPE", wape, rows[m][1]), ("bias", bias, rows[m][3]), ("MASE", mase, rows[m][2])):
            ok = (mine is None and stored is None) or (
                mine is not None and stored is not None and _close(mine, float(stored), 1e-4 + 1e-6 * abs(mine))
            )
            add(f"{m}: {label} recomputed from the stored backtest", ok, f"mine {mine}, stored {stored}")
        add(
            f"{m}: the 80% band contains the forecast in every month",
            all(lo <= v <= hi for lo, v, hi in zip(forecast[m]["lo80"], forecast[m]["forecast"], forecast[m]["hi80"], strict=True)),
        )
        add(f"{m}: 6 backtest months and 12 forecast months", len(f) == 6 and len(forecast[m]["forecast"]) == 12)
    sn = "SeasonalNaive"
    add(
        "SeasonalNaive backtest is last year's months (exact)",
        all(_close(a, b, 0.0051) for a, b in zip(backtest[sn]["forecast"], [train[len(train) - 12 + k] for k in range(6)], strict=True)),
    )
    add(
        "SeasonalNaive forecast is last year's months (exact)",
        all(_close(a, b, 0.0051) for a, b in zip(forecast[sn]["forecast"], [y[len(y) - 12 + k] for k in range(12)], strict=True)),
    )
    for part, field, size in (
        ("backtest", "forecast", 6),
        ("forecast", "forecast", 12),
        ("forecast", "lo80", 12),
        ("forecast", "hi80", 12),
    ):
        src = backtest if part == "backtest" else forecast
        mean = [sum(src[m][field][k] for m in ENSEMBLE) / 3 for k in range(size)]
        add(
            f"Ensemble {part} {field} is the mean of AutoETS, AutoARIMA and Theta",
            all(_close(a, b, 0.0151) for a, b in zip(src["Ensemble"][field], mean, strict=True)),
        )
    wapes = {m: float(rows[m][1]) for m in METHODS if rows[m][1] is not None}
    selected = [m for m in METHODS if rows[m][0]]
    add(
        "exactly one method is selected and it has the lowest WAPE",
        len(selected) == 1 and wapes[selected[0]] <= min(wapes.values()) + 1e-9,
        str(selected),
    )
    return out


def verify(conn, series: tuple[str, ...] = DEFAULT_SERIES) -> list[Check]:
    cursor = conn.cursor()
    batch = cursor.execute(
        "SELECT TOP 1 RunBatchId FROM [plan].[ModelRun] WHERE RunBatchId IS NOT NULL ORDER BY RunAtUtc DESC, RunId DESC"
    ).fetchone()
    if batch is None:
        return [Check("-", "a run exists in plan.ModelRun", False)]
    as_of = cursor.execute("SELECT ActualsThrough FROM [demo].[SyntheticDataNotice]").fetchone()[0]
    out: list[Check] = []
    for key in series:
        rows = {
            r[0]: tuple(r[1:])
            for r in cursor.execute(
                "SELECT Method, IsSelected, WAPE, MASE, Bias, BacktestJson, ForecastJson, HistoryMonths FROM [plan].[ModelRun] "
                "WHERE RunBatchId = ? AND SeriesKey = ?",
                batch[0],
                key,
            ).fetchall()
        }
        out += verify_series(conn, key, as_of, rows) if rows else [Check(key, "the series is in the run", False)]
    return out


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "database" / "tools"))
    import migrate

    conn = migrate.connect()
    try:
        checks = verify(conn, tuple(argv) or DEFAULT_SERIES)
    finally:
        conn.close()
    failed = [c for c in checks if not c.ok]
    for c in checks:
        print(("PASS " if c.ok else "FAIL ") + f"{c.series:20s} {c.name}" + ("" if c.ok else f"  [{c.detail}]"))
    print(f"\n{len(checks) - len(failed)} of {len(checks)} checks passed" + ("" if not failed else f", {len(failed)} FAILED"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
