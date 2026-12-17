"""CLD-08 precondition: the monthly roll-forward runs as a member of role_jobs only (what `id-jobs` is in Azure).

test_rollforward.py runs the job as the owner (dbo), so it cannot show that role_jobs has every right the job needs. Here the same job
code rolls a throw-away database FinanceHub_jobs (seed state, dropped afterwards) as a temporary user WITHOUT LOGIN in role_jobs.
The first roll from 2026-09 to 2026-10 enters the new fiscal year, so it also creates the FY27 Budget and publishes an official
version: the widest path of the job. (The nightly cleanup is proven as role_jobs in test_nightly_cleanup.py.)
"""

import datetime as dt
import os
import subprocess
import sys
import uuid

import helpers
import pytest
from conftest import fetch_all

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip this module
pytestmark = pytest.mark.db

JOBS_DB = "FinanceHub_jobs"


@pytest.fixture(scope="module")
def jobs_db():
    if not os.environ.get("FINANCEHUB_CONN"):
        pytest.skip("FINANCEHUB_CONN is not set")
    import build_seed_db

    try:
        conn_string = build_seed_db.ensure(JOBS_DB, rebuild=True)
        connection = pyodbc.connect(conn_string, autocommit=False)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot build {JOBS_DB}: {exc}")
    connection.cursor().execute("SET LOCK_TIMEOUT 30000")
    try:
        yield connection
    finally:
        connection.close()
        build_seed_db.drop_database(JOBS_DB)


def test_rollforward_runs_with_the_rights_of_role_jobs_only(jobs_db):
    import rollforward

    conn = jobs_db
    name = f"t_jobs_{uuid.uuid4().hex[:6]}"
    cursor = conn.cursor()
    cursor.execute(f"CREATE USER [{name}] WITHOUT LOGIN")
    cursor.execute(f"ALTER ROLE [role_jobs] ADD MEMBER [{name}]")
    conn.commit()
    roles = [r[0] for r in fetch_all(
        conn, "SELECT r.name FROM sys.database_principals u JOIN sys.database_role_members m ON m.member_principal_id = u.principal_id "
              "JOIN sys.database_principals r ON r.principal_id = m.role_principal_id WHERE u.name = ?", name)]
    assert roles == ["role_jobs"], "the test user has no other right than role_jobs"

    cursor.execute(f"EXECUTE AS USER = '{name}'")
    try:
        result = rollforward.run(conn, target=dt.date(2026, 10, 31))
    finally:
        conn.rollback()
        conn.cursor().execute("REVERT")
        conn.commit()

    assert [m["month"] for m in result["months"]] == ["2026-10-31"]
    assert result["months"][0]["budget"] is not None, "entering Oct-26 creates the FY27 Budget"
    made = fetch_all(conn, "SELECT COUNT(*) FROM [plan].ForecastVersion WHERE IsOfficial = 1 AND AsOfDate = '2026-10-31'")[0][0]
    assert made == 0, "job-official makes the official version of the new month (milestone 4.7)"
    runs = fetch_all(conn, "SELECT [Status] FROM app.JobRun WHERE JobName = 'rollforward'")
    assert [r[0] for r in runs] == ["Succeeded"]
    assert fetch_all(conn, "SELECT ActualsThrough FROM demo.SyntheticDataNotice")[0][0] == dt.date(2026, 10, 31)


def test_both_jobs_run_as_scripts_from_the_tree_the_image_copies(jobs_db, tmp_path):
    """The Dockerfile copies an explicit list of files (owner condition for the public image). Stage exactly that list in a temp folder
    and run both jobs as scripts from there, the way the Container Apps Jobs do: if a job opened a file that is not in the list, this fails."""
    import build_seed_db

    app = helpers.stage_job_image(tmp_path)
    env = {**os.environ, "FINANCEHUB_CONN": build_seed_db.conn_string_for(JOBS_DB), "PYTHONDONTWRITEBYTECODE": "1"}
    for script, args in (("jobs/rollforward.py", ["--to", "2026-11"]), ("jobs/nightly_cleanup.py", [])):
        result = subprocess.run([sys.executable, "-I", script, *args], cwd=app, env=env, capture_output=True, text=True, check=False)
        assert result.returncode == 0, f"{script}: {result.stderr[-800:]}"
    names = [r[0] for r in fetch_all(jobs_db, "SELECT JobName FROM app.JobRun WHERE [Status] = 'Succeeded' ORDER BY JobRunId")]
    assert names[-2:] == ["rollforward", "nightly_cleanup"]
    assert fetch_all(jobs_db, "SELECT ActualsThrough FROM demo.SyntheticDataNotice")[0][0] == dt.date(2026, 11, 30)
