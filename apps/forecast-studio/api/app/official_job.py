"""job-official: publishes the official forecast version of the month (FORECAST_STUDIO.md section 8).

    python -m app.official_job

It runs every day (05:00 UTC, after the roll-forward and the baseline job) and publishes `FC <Mon-YY of the first forecast month>`
with the default drivers, the app's engine and the most accurate baseline method of every series, only when
  * the roll-forward has closed the last calendar month,
  * that month has no published official version yet, and
  * the statistical baseline for it exists.
Otherwise it does nothing and tries again the next day; from the 3rd of the month on, still not being able to publish makes the run
fail, so the failed-job alert e-mails the owner. The database allows one official version per month (V019).

Until this engine has published its first version, a day with nothing to do is used for a rehearsal: the whole publish runs on a
throw-away version inside a transaction that is rolled back, so a problem shows up before the month it matters. Nothing is kept.

Every run writes a row to app.JobRun (JobName `official_version`). It runs as id-jobs (role_jobs).
"""

from __future__ import annotations

import json
import sys
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from engine import ENGINE_VERSION, calculate
from engine.drivers import Drivers
from engine.state import EngineSettings, HistoryState

from . import baseline, db, payload, settings
from .defaults import default_drivers
from .drafts import draft_name
from .history import Actuals, build_history, engine_settings, load_actuals

JOB_NAME = "official_version"
LOCK_NAME = "fpa-official-version"
PUBLISHED_BY = "System (monthly job)"
COMMENT = "Official monthly forecast: statistical baseline + driver assumptions"  # the text of every official version
# What changed in the method, by engine version. The first official version made by a new engine says it in its comment (which Power BI
# shows as the version comment), so that a viewer who sees the forecast move against the month before can read one reason for it.
METHOD_CHANGES = {
    "1.1.0": "price increase on January renewals only",
    "1.2.0": "hiring keeps fractions of people; customer collection from measured days",
}
LATE_DAY = 3  # from this day of the month on, a version that cannot be published is a failure


class JobError(RuntimeError):
    pass


@dataclass(frozen=True)
class Inputs:
    actuals: Actuals
    history: HistoryState
    settings: EngineSettings
    drivers: Drivers
    run: baseline.ModelRunData | None


def last_closed_month(today: date) -> date:
    return today.replace(day=1) - timedelta(days=1)


def load_inputs(conn) -> Inputs:
    actuals = load_actuals(conn)
    history = build_history(actuals)
    run = baseline.load_model_run(conn, actuals.as_of, list(history.months))
    return Inputs(actuals, history, engine_settings(actuals), default_drivers(actuals), run)


def official_payload(inputs: Inputs, version_id: int) -> dict:
    result = calculate(inputs.history, inputs.drivers, [], inputs.settings, "base")
    return payload.build(
        inputs.actuals, inputs.history, inputs.run, result, result, version_id=version_id, forecast_case="Base"
    )  # no adjustments: the drivers-only step is the final one


def official_comment(conn) -> str:
    """The comment of the next official version: the usual text, and every method change since the last official version when this
    engine has not made one yet (the very first official version has nothing to be compared with)."""
    cursor = conn.cursor()
    if cursor.execute("SELECT 1 FROM [plan].[ForecastVersion] WHERE IsOfficial = 1 AND EngineVersion = ?", ENGINE_VERSION).fetchone():
        return COMMENT
    last = cursor.execute(
        "SELECT TOP 1 EngineVersion FROM [plan].[ForecastVersion] WHERE IsOfficial = 1 AND Status = N'Published' ORDER BY VersionId DESC"
    ).fetchone()
    if not last:
        return COMMENT
    since, now = _engine_number(last[0]), _engine_number(ENGINE_VERSION)
    notes = [text for version, text in METHOD_CHANGES.items() if since < _engine_number(version) <= now]
    return f"{COMMENT}. Method change: {'; '.join(notes)}." if notes else COMMENT


def _engine_number(version: str | None) -> tuple[int, ...]:
    """'1.2.0' -> (1, 2, 0). A version that is not a number (the old sample engine, 'sample-0.1') is older than every real one."""
    try:
        return tuple(int(part) for part in (version or "").split("."))
    except ValueError:
        return (0,)


def _new_version(conn, name: str, as_of: date, *, official: bool, session_id: str | None) -> int:
    row = (
        conn.cursor()
        .execute(
            "SET NOCOUNT ON; DECLARE @new TABLE (Id INT); "
            "INSERT INTO [plan].[ForecastVersion] (VersionName, AsOfDate, [Status], ForecastCase, SessionId, IsOfficial, IsSeed, Comment) "
            "OUTPUT INSERTED.VersionId INTO @new VALUES (?, ?, N'Draft', N'Base', ?, ?, 0, ?); SELECT Id FROM @new",
            name,
            as_of,
            session_id,
            int(official),
            official_comment(conn) if official else COMMENT,
        )
        .fetchone()
    )
    return row[0]


def _store(conn, inputs: Inputs, version_id: int, session_id: str | None) -> tuple[float, float, float, float]:
    """The drivers and the figures of one version, through the procedure. Not committed here."""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM [plan].[DriverSet] WHERE VersionId = ?", version_id)
    cursor.execute(
        "INSERT INTO [plan].[DriverSet] (VersionId, ScenarioId, ScenarioName, DriversJson) VALUES (?, N'base', N'Base', ?)",
        version_id,
        inputs.drivers.model_dump_json(),
    )
    cursor.execute(
        "EXEC [plan].[usp_PublishVersion] @VersionId = ?, @SessionId = ?, @PayloadJson = ?, @PublishedBy = ?",
        version_id,
        session_id,
        json.dumps(official_payload(inputs, version_id)),
        PUBLISHED_BY,
    )
    revenue, ebitda, arr, cash = (float(v) for v in cursor.fetchone())
    return revenue, ebitda, arr, cash


def _figures(totals: tuple[float, float, float, float]) -> str:
    revenue, ebitda, arr, cash = totals
    return f"revenue {revenue:,.0f}, EBITDA {ebitda:,.0f}, closing ARR {arr:,.0f}, closing cash {cash:,.0f} EUR"


def publish_official(conn, inputs: Inputs) -> str:
    """One transaction: either the whole version is published or nothing is written."""
    as_of = inputs.history.as_of
    name = draft_name(inputs.history.months[0])  # the same naming rule as a visitor's draft
    row = conn.cursor().execute("SELECT VersionId FROM [plan].[ForecastVersion] WHERE IsOfficial = 1 AND AsOfDate = ?", as_of).fetchone()
    version_id = row[0] if row else _new_version(conn, name, as_of, official=True, session_id=None)  # reuse an unfinished one
    totals = _store(conn, inputs, version_id, None)
    conn.commit()
    return f"published {name}: {_figures(totals)}"


def rehearse(conn, inputs: Inputs) -> str:
    """The same publish on a throw-away visitor version, rolled back."""
    session_id = str(uuid.uuid4())
    try:
        version_id = _new_version(conn, "Rehearsal", inputs.history.as_of, official=False, session_id=session_id)
        totals = _store(conn, inputs, version_id, session_id)
    finally:
        conn.rollback()
    return f"rehearsal passed, nothing kept: {_figures(totals)}"


def _decide(conn, today: date) -> str:
    due = last_closed_month(today)
    as_of = conn.cursor().execute("SELECT ActualsThrough FROM [demo].[SyntheticDataNotice]").fetchone()[0]

    def wait(reason: str) -> str:
        if today.day >= LATE_DAY:
            raise JobError(f"the official version is overdue: {reason}")
        return f"waiting: {reason}"

    if as_of < due:
        return wait(f"the roll-forward has not closed {due:%b %Y} yet")
    published = (
        conn.cursor()
        .execute(
            "SELECT VersionName FROM [plan].[ForecastVersion] WHERE IsOfficial = 1 AND AsOfDate = ? AND [Status] = N'Published'", as_of
        )
        .fetchone()
    )
    if published:
        message = f"{published[0]} is already published; nothing to do"
        proven = (
            conn.cursor()
            .execute("SELECT 1 FROM [plan].[ForecastVersion] WHERE IsOfficial = 1 AND EngineVersion = ?", ENGINE_VERSION)
            .fetchone()
        )
        if not proven:
            inputs = load_inputs(conn)
            message += f"; {rehearse(conn, inputs)}" if inputs.run else "; no rehearsal: no statistical baseline yet"
        return message
    inputs = load_inputs(conn)
    if inputs.run is None:
        return wait(f"no statistical baseline for {as_of:%b %Y} yet")
    return publish_official(conn, inputs)


def _start(conn) -> int:
    row = (
        conn.cursor()
        .execute(
            "SET NOCOUNT ON; DECLARE @new TABLE (Id BIGINT); INSERT INTO [app].[JobRun] (JobName, [Status]) OUTPUT INSERTED.JobRunId "
            "INTO @new VALUES (?, N'Running'); SELECT Id FROM @new",
            JOB_NAME,
        )
        .fetchone()
    )
    conn.commit()
    return row[0]


def _finish(conn, run_id: int, status: str, message: str) -> None:
    conn.rollback()
    conn.cursor().execute(
        "UPDATE [app].[JobRun] SET FinishedAtUtc = SYSUTCDATETIME(), [Status] = ?, Message = ? WHERE JobRunId = ?",
        status,
        message[:1000],
        run_id,
    )
    conn.commit()


def run(conn, today: date | None = None) -> str:
    """One run; returns what happened. `today` replaces the clock (tests)."""
    from . import case_sync  # here, not at the top: case_sync uses this module
    today = today or datetime.now(UTC).date()
    run_id = _start(conn)
    try:
        lock = conn.cursor().execute(
            "DECLARE @r INT; EXEC @r = sys.sp_getapplock @Resource = ?, @LockMode = N'Exclusive', @LockOwner = N'Session', "
            "@LockTimeout = 0; SELECT @r",
            LOCK_NAME,
        )
        if lock.fetchone()[0] < 0:
            raise JobError("another official-version run is active; this one did nothing")
        conn.commit()
        sync_error: Exception | None = None
        try:
            message = _decide(conn, today)
            # The official version (if there was one to publish) is committed by now. The system cases (Base, Upside, Downside in the
            # demo schema) are brought in line with the engine as a step of their own: a failure here is reported loudly but can never
            # undo or hold back the publish (milestone 5.0).
            try:
                message += "; " + case_sync.describe(case_sync.sync(conn))
            except Exception as exc:  # noqa: BLE001  (reported below, after the lock is released)
                conn.rollback()
                sync_error = exc
        finally:
            conn.rollback()
            conn.cursor().execute("EXEC sys.sp_releaseapplock @Resource = ?, @LockOwner = N'Session'", LOCK_NAME)
            conn.commit()
        if sync_error is not None:
            raise JobError(  # the handler below records it as a failed run, and the exit code alerts the owner
                f"{message}; the forecast cases were NOT updated: {type(sync_error).__name__}: {sync_error}"
            ) from sync_error
        _finish(conn, run_id, "Succeeded", message)
        return message
    except Exception as exc:
        _finish(conn, run_id, "Failed", f"{type(exc).__name__}: {exc}")
        raise


def main() -> int:
    settings.load_env()  # a PC reads api/.env; in Azure the variables come from the job
    conn = db.connect()
    try:
        print(f"{JOB_NAME}: {run(conn)}")
    except Exception as exc:  # noqa: BLE001  (the exit code is what the platform alerts on)
        print(f"{JOB_NAME} failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
