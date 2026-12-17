"""Nightly cleanup of visitor data. Seed rows are never touched.

Usage (from the ``database`` folder)::

    python jobs/nightly_cleanup.py

It does five things, then writes a row to app.JobRun:
  1. removes network hashes: blanks app.Session.IpHash of sessions older than 23 hours and deletes app.RateLimit windows older
     than a day (their keys can hold a hash). The job runs nightly, so no hash is kept longer than 48 hours. It goes first and
     is committed on its own, so a failure further down cannot keep a hash;
  2. runs ap.usp_Cleanup: visitor invoices older than 30 days or beyond the newest 300 (never Source = 'Seed');
  3. hides (archives) visitor versions published more than 30 days ago or beyond the cap (setting Publish.KeepVisitorVersions,
     20): official and seed versions never;
  4. deletes visitor versions that were never published (Draft, Submitted, Approved, with their driver sets, adjustments and
     acknowledgements) whose session is gone or was last seen more than 30 days ago, through plan.usp_DeleteStaleDrafts;
  5. deletes app.AiUsage and app.Session rows older than 30 days. A session that still owns a published version is kept, so
     its visitor can still archive it (invoices cannot block: step 2 has removed every visitor invoice older than 30 days).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jobcommon  # noqa: E402

JOB_NAME = "nightly_cleanup"
LOCK_NAME = "fpa-nightly-cleanup"
MAX_AGE_DAYS = 30
HASH_MAX_AGE_HOURS = 23  # a nightly run then removes every network hash before it is 48 hours old


def run(conn) -> dict:
    run_id = jobcommon.start_job_run(conn, JOB_NAME)
    if not jobcommon.take_lock(conn, LOCK_NAME):
        jobcommon.finish_job_run(conn, run_id, "Failed", "Another cleanup is running; this run did nothing.")
        raise RuntimeError("another cleanup is running")
    try:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE [app].[Session] SET IpHash = NULL WHERE IpHash IS NOT NULL AND CreatedAtUtc < DATEADD(HOUR, ?, SYSUTCDATETIME())",
            -HASH_MAX_AGE_HOURS,
        )
        hashes = cursor.rowcount
        cursor.execute("DELETE FROM [app].[RateLimit] WHERE WindowStartUtc < DATEADD(DAY, -1, SYSUTCDATETIME())")
        rate_limits = cursor.rowcount
        conn.commit()

        cursor.execute("EXEC [ap].[usp_Cleanup]")
        invoices = cursor.fetchone()[0]
        conn.commit()

        cursor.execute("SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = N'Publish.KeepVisitorVersions'")
        row = cursor.fetchone()
        keep = int(row[0]) if row else 20
        cursor.execute(
            "SELECT VersionId FROM (SELECT VersionId, PublishedAtUtc, ROW_NUMBER() OVER (ORDER BY PublishedAtUtc DESC, VersionId DESC) AS Rn "
            "FROM [plan].[ForecastVersion] WHERE [Status] = N'Published' AND IsOfficial = 0 AND IsSeed = 0) v "
            "WHERE Rn > ? OR PublishedAtUtc < DATEADD(DAY, ?, SYSUTCDATETIME())",
            keep, -MAX_AGE_DAYS,
        )
        doomed = [r[0] for r in cursor.fetchall()]
        for version_id in doomed:
            cursor.execute("EXEC [plan].[usp_ArchiveVersion] @VersionId = ?, @SessionId = NULL", version_id)
            conn.commit()

        cursor.execute("EXEC [plan].[usp_DeleteStaleDrafts] @OlderThanDays = ?", MAX_AGE_DAYS)  # before the sessions go
        drafts = cursor.fetchone()[0]
        conn.commit()

        cursor.execute("DELETE FROM [app].[AiUsage] WHERE CreatedAtUtc < DATEADD(DAY, ?, SYSUTCDATETIME())", -MAX_AGE_DAYS)
        usage = cursor.rowcount
        cursor.execute(
            "DELETE s FROM [app].[Session] s WHERE s.LastSeenAtUtc < DATEADD(DAY, ?, SYSUTCDATETIME()) AND NOT EXISTS "
            "(SELECT 1 FROM [plan].[ForecastVersion] v WHERE v.SessionId = s.SessionId AND v.[Status] = N'Published')",
            -MAX_AGE_DAYS,
        )
        sessions = cursor.rowcount
        conn.commit()

        result = {
            "hashes_removed": hashes,
            "invoices_deleted": invoices,
            "versions_archived": len(doomed),
            "drafts_deleted": drafts,
            "ai_usage_deleted": usage,
            "sessions_deleted": sessions,
            "rate_limits_deleted": rate_limits,
        }
        jobcommon.finish_job_run(conn, run_id, "Succeeded",
                                 f"invoices deleted {invoices}; versions archived {len(doomed)}; drafts deleted {drafts}; AI usage rows deleted {usage}; "
                                 f"sessions deleted {sessions}; rate-limit rows deleted {rate_limits}; network hashes removed {hashes}")
        return result
    except Exception as exc:
        jobcommon.finish_job_run(conn, run_id, "Failed", f"{type(exc).__name__}: {exc}")
        raise
    finally:
        jobcommon.release_lock(conn, LOCK_NAME)


def main() -> int:
    jobcommon.load_env()
    conn = jobcommon.connect()
    try:
        result = run(conn)
    finally:
        conn.close()
    print("cleanup done:", ", ".join(f"{k} {v}" for k, v in result.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
