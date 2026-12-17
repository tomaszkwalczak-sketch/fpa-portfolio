"""Baseline job: the statistical forecast that the drivers are measured against (FORECAST_STUDIO.md sections 5.2 and 8).

Usage (from this folder, with FINANCEHUB_CONN set, or from database/.env on the PC)::

    python baseline_job.py            # compute and write plan.ModelRun, or skip when nothing changed
    python baseline_job.py --force    # compute and write even if the inputs are unchanged

What it does, in order (and writes one row to app.JobRun):
  1. reads the actuals of the series at the level of the drivers (subscription revenue by region, the other revenue accounts and the 8
     non-payroll accounts company-wide: 14 series; the accounts and regions come from the database, only the one account with regional
     drivers is named, in baselinelib) for all months up to the as-of month, at most 36;
  2. if the history, the rules and the library version are exactly those of the latest run it stops ("unchanged"): actuals change once a
     month, so most nights cost a few seconds and write nothing;
  3. fits 5 methods per series (AutoETS, AutoARIMA, Theta, seasonal naive, ensemble), hides the last 6 months for a blind backtest, and
     forecasts the next 12 months with an 80% band; a method that cannot fit is replaced by the next one and flagged;
  4. writes one row per series and method (14 x 5) to plan.ModelRun in one transaction (one batch id), the most accurate method of each
     series gets IsSelected = 1, and keeps only the newest 5 runs.
It runs as id-jobs (database role role_jobs: SELECT on demo, INSERT/DELETE on plan.ModelRun, INSERT/UPDATE on app.JobRun).
"""

from __future__ import annotations

import sys
import time
import uuid
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
# jobcommon.py (connection, JobRun rows, run lock) is shared with the database jobs: in the image it sits next to this file, in the
# repository it is database/jobs/.
for candidate in (HERE, *(p / "database" / "jobs" for p in HERE.parents)):
    if (candidate / "jobcommon.py").is_file():
        sys.path.insert(0, str(candidate))
        break
sys.path.insert(0, str(HERE))
import baselinelib as lib  # noqa: E402
import jobcommon  # noqa: E402

JOB_NAME = "baseline"
LOCK_NAME = "fpa-baseline"
KEEP_RUNS = 5


class NothingToDo(Exception):
    pass


# ----------------------------------------------------------------------------- reading


def load_inputs(conn) -> tuple[date, list[date], list[date], dict[str, list[float]]]:
    """(as-of month, the history months oldest first, the 12 forecast months, series key -> monthly actuals)."""
    cursor = conn.cursor()
    cursor.execute("SELECT ActualsThrough FROM [demo].[SyntheticDataNotice]")
    rows = cursor.fetchall()
    if len(rows) != 1:
        raise RuntimeError("demo.SyntheticDataNotice must hold exactly one row.")
    as_of: date = rows[0][0]
    cursor.execute(
        "SELECT TOP (?) [Date] FROM [demo].[Date] WHERE IsMonthEnd = 1 AND [Date] <= ? "
        "AND DateKey >= (SELECT MIN(DateKey) FROM [demo].[Financials] WHERE ScenarioKey = 1) ORDER BY [Date] DESC",
        lib.MAX_HISTORY,
        as_of,
    )
    history = [r[0] for r in cursor.fetchall()][::-1]
    cursor.execute("SELECT TOP (12) [Date] FROM [demo].[Date] WHERE IsMonthEnd = 1 AND [Date] > ? ORDER BY [Date]", as_of)
    forecast = [r[0] for r in cursor.fetchall()]
    if len(forecast) < lib.HORIZON or len(history) < lib.MIN_HISTORY:
        raise RuntimeError(
            f"demo.Date must hold {lib.HORIZON} month-ends after the as-of month and the actuals at least {lib.MIN_HISTORY} months."
        )
    position = {d.year * 10000 + d.month * 100 + d.day: i for i, d in enumerate(history)}

    cursor.execute("SELECT Region FROM [demo].[Region] ORDER BY SortOrder, RegionKey")
    regions = [r[0] for r in cursor.fetchall()]
    cursor.execute(
        "SELECT AccountCode, IsRevenue FROM [demo].[Account] WHERE IsRevenue = 1 OR CostType = N'Non-Payroll' "
        "ORDER BY IsRevenue DESC, AccountCode"
    )
    accounts = [r[0] for r in cursor.fetchall()]
    series = {lib.series_key(code, region): [0.0] * len(history) for code in accounts for region in regions}

    first_key, last_key = min(position), max(position)
    cursor.execute(
        "SELECT a.AccountCode, r.Region, f.DateKey, SUM(f.Amount) FROM [demo].[Financials] f "
        "JOIN [demo].[Account] a ON a.AccountKey = f.AccountKey JOIN [demo].[Region] r ON r.RegionKey = f.RegionKey "
        "WHERE f.ScenarioKey = 1 AND f.DateKey BETWEEN ? AND ? AND (a.IsRevenue = 1 OR a.CostType = N'Non-Payroll') "
        "GROUP BY a.AccountCode, r.Region, f.DateKey",
        first_key,
        last_key,
    )
    for code, region, date_key, amount in cursor.fetchall():
        key = lib.series_key(code, region)  # a company-wide account adds its regions up
        if key in series and date_key in position:
            series[key][position[date_key]] += float(amount or 0)
    return as_of, history, forecast, series


def latest_hash(conn) -> tuple[str | None, str | None]:
    row = (
        conn.cursor()
        .execute(
            "SELECT TOP 1 InputHash, CONVERT(NVARCHAR(19), RunAtUtc, 120) FROM [plan].[ModelRun] "
            "WHERE InputHash IS NOT NULL ORDER BY RunAtUtc DESC, RunId DESC"
        )
        .fetchone()
    )
    return (row[0], row[1]) if row else (None, None)


# ----------------------------------------------------------------------------- writing


INSERT = (
    "INSERT INTO [plan].[ModelRun] (AsOfDate, SeriesKey, Method, IsSelected, WAPE, MASE, Bias, BacktestJson, ForecastJson, FallbackUsed, "
    "RunAtUtc, RunBatchId, InputHash, HistoryMonths, SeasonalUsed, FallbackMethod, FallbackReason, LibraryVersion) "
    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def write_results(
    conn, as_of: date, history: list[date], forecast: list[date], results: list[lib.SeriesResult], digest: str, library: str
) -> str:
    cursor = conn.cursor()
    cursor.execute("SELECT CONVERT(DATETIME2(0), SYSUTCDATETIME())")
    run_at = cursor.fetchone()[0]
    batch = str(uuid.uuid4())
    test_months = history[-lib.TEST_MONTHS :]
    params = []
    for r in results:
        for m in r.methods:
            params.append(
                (
                    as_of,
                    r.key,
                    m.method,
                    1 if m.is_selected else 0,
                    m.wape,
                    m.mase,
                    m.bias,
                    lib.backtest_json(test_months, r.actual_test, m.backtest),
                    lib.forecast_json(forecast, m),
                    1 if m.fallback_used else 0,
                    run_at,
                    batch,
                    digest,
                    r.history_months,
                    1 if m.seasonal_used else 0,
                    m.fallback_method,
                    m.fallback_reason,
                    library,
                )
            )
    cursor.executemany(INSERT, params)
    conn.commit()
    return batch


def prune(conn) -> None:
    """Keep only the newest KEEP_RUNS runs (and drop rows from before V017, which have no batch)."""
    conn.cursor().execute(
        "DELETE FROM [plan].[ModelRun] WHERE RunBatchId IS NULL OR RunBatchId NOT IN "
        "(SELECT TOP (?) RunBatchId FROM [plan].[ModelRun] WHERE RunBatchId IS NOT NULL GROUP BY RunBatchId ORDER BY MAX(RunAtUtc) DESC, MAX(RunId) DESC)",  # noqa: E501
        KEEP_RUNS,
    )
    conn.commit()


# ----------------------------------------------------------------------------- the run


def summary(results: list[lib.SeriesResult], skipped: list[str], seconds: float) -> str:
    report = lib.fit_report(results)
    parts = [f"{len(results)} series x {len(lib.METHODS)} methods in {seconds:.0f} s"]
    for method, c in report.items():
        parts.append(f"{method}: seasonal {c['seasonal']}/{c['series']}, fallback {c['fallback']}")
    if skipped:
        parts.append(f"skipped {len(skipped)}: {'; '.join(skipped)[:200]}")
    return "; ".join(parts)


def run(conn, fitter: lib.Fitter | None = None, force: bool = False) -> dict:
    run_id = jobcommon.start_job_run(conn, JOB_NAME)
    if not jobcommon.take_lock(conn, LOCK_NAME):
        jobcommon.finish_job_run(conn, run_id, "Failed", "Another baseline run is in progress; this run did nothing.")
        raise RuntimeError("another baseline run is in progress")
    try:
        started = time.perf_counter()
        if fitter is None:
            import fitters  # imported here: the statistics library is heavy and an unchanged night does not need it

            fitter = fitters.StatsforecastFitter()
        library = fitter.version if hasattr(fitter, "version") else "test fitter"
        as_of, history, forecast, series = load_inputs(conn)
        digest = lib.input_hash(as_of, history, series, library)
        previous, previous_at = latest_hash(conn)
        if previous == digest and not force:
            message = f"Skipped: the inputs are unchanged since the run of {previous_at} UTC (as-of {as_of:%Y-%m})."
            jobcommon.finish_job_run(conn, run_id, "Succeeded", message)
            return {"skipped": True, "message": message}
        results, skipped = [], []
        for key, values in series.items():
            try:
                results.append(lib.run_series(key, values, fitter))
            except lib.FitError as exc:
                skipped.append(f"{key} ({exc})")
        if not results:
            raise RuntimeError("no series could be fitted: " + "; ".join(skipped)[:300])
        batch = write_results(conn, as_of, history, forecast, results, digest, library)
        prune(conn)
        seconds = time.perf_counter() - started
        message = summary(results, skipped, seconds)
        jobcommon.finish_job_run(conn, run_id, "Succeeded", message)
        return {
            "skipped": False,
            "batch": batch,
            "series": len(results),
            "rows": len(results) * len(lib.METHODS),
            "message": message,
            "report": lib.fit_report(results),
            "seconds": seconds,
        }
    except Exception as exc:
        jobcommon.finish_job_run(conn, run_id, "Failed", f"{type(exc).__name__}: {exc}")
        raise
    finally:
        jobcommon.release_lock(conn, LOCK_NAME)


def main(argv: list[str]) -> int:
    jobcommon.load_env()
    conn = jobcommon.connect()
    try:
        result = run(conn, force="--force" in argv)
    finally:
        conn.close()
    print("baseline done:", result["message"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
