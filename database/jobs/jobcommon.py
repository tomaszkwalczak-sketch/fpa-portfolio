"""Shared helpers of the jobs: connection, JobRun rows and the single-run lock."""

from __future__ import annotations

import contextlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools"))
sys.path.insert(0, str(HERE.parent / "seed"))
import migrate  # noqa: E402


def load_env() -> None:
    with contextlib.suppress(ImportError):
        from dotenv import load_dotenv

        load_dotenv(HERE.parent / ".env")


def connect():
    """A connection from FINANCEHUB_CONN. Every connection waits for a lock at most 30 seconds (docs/DEPLOYMENT.md, section 5)."""
    conn = migrate.connect()
    conn.cursor().execute("SET LOCK_TIMEOUT 30000")
    return conn


def start_job_run(conn, name: str) -> int:
    """Write a Running row to app.JobRun and commit it at once, so a crash still leaves a trace."""
    cursor = conn.cursor()
    cursor.execute(
        "SET NOCOUNT ON; DECLARE @new TABLE (Id BIGINT); INSERT INTO [app].[JobRun] (JobName, [Status]) OUTPUT INSERTED.JobRunId INTO @new "
        "VALUES (?, N'Running'); SELECT Id FROM @new",
        name,
    )
    run_id = cursor.fetchone()[0]
    conn.commit()
    return run_id


def finish_job_run(conn, run_id: int, status: str, message: str) -> None:
    conn.rollback()
    conn.cursor().execute(
        "UPDATE [app].[JobRun] SET FinishedAtUtc = SYSUTCDATETIME(), [Status] = ?, Message = ? WHERE JobRunId = ?",
        status, message[:1000], run_id,
    )
    conn.commit()


def take_lock(conn, resource: str) -> bool:
    """A session-level application lock: a second run of the same job fails at once instead of waiting."""
    cursor = conn.cursor()
    cursor.execute(
        "DECLARE @r INT; EXEC @r = sys.sp_getapplock @Resource = ?, @LockMode = N'Exclusive', @LockOwner = N'Session', @LockTimeout = 0; "
        "SELECT @r",
        resource,
    )
    result = cursor.fetchone()[0]
    conn.commit()
    return result >= 0


def release_lock(conn, resource: str) -> None:
    with contextlib.suppress(Exception):
        conn.cursor().execute("EXEC sys.sp_releaseapplock @Resource = ?, @LockOwner = N'Session'", resource)
        conn.commit()
