"""FS-13: the baseline job on a throw-away database (FinanceHub_baseline, seed state, as-of 2026-09, dropped afterwards).

The job runs as a temporary user WITHOUT LOGIN in role_jobs only (what `id-jobs` is in Azure), so the test also proves that role_jobs has
every right the job needs. Most tests use a fake fitter, so they check the job (reading, writing, skipping, retention, fallback flags)
and not the statistics library; test_baseline_numbers.py checks the real numbers.
"""

import contextlib
import json
import os
import sys
import uuid
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "forecast-studio" / "jobs" / "baseline"))
sys.path.insert(0, str(ROOT / "database" / "tools"))
sys.path.insert(0, str(ROOT / "apps" / "forecast-studio" / "tools"))
import baseline_job  # noqa: E402
from test_baselinelib import Fake  # noqa: E402

pyodbc = pytest.importorskip("pyodbc")
pytestmark = pytest.mark.db

SQL_CHECK = Path(__file__).resolve().parent / "sql" / "fs13_check.sql"
DB = "FinanceHub_baseline"


@pytest.fixture(scope="module")
def baseline_cs():
    if not os.environ.get("FINANCEHUB_CONN"):
        pytest.skip("FINANCEHUB_CONN is not set")
    import build_seed_db

    try:
        conn_string = build_seed_db.ensure(DB, rebuild=True)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot build {DB}: {exc}")
    yield conn_string
    build_seed_db.drop_database(DB)


@pytest.fixture(scope="module")
def baseline_db(baseline_cs):
    connection = pyodbc.connect(baseline_cs, autocommit=False)
    connection.cursor().execute("SET LOCK_TIMEOUT 30000")
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def db(baseline_db):
    baseline_db.cursor().execute("DELETE FROM [plan].ModelRun")
    baseline_db.cursor().execute("DELETE FROM app.JobRun WHERE JobName = N'baseline'")
    baseline_db.commit()
    yield baseline_db
    baseline_db.cursor().execute("DELETE FROM [plan].ModelRun")
    baseline_db.commit()


@contextlib.contextmanager
def as_role_jobs(connection):
    name = f"t_jobs_{uuid.uuid4().hex[:6]}"
    cursor = connection.cursor()
    cursor.execute(f"CREATE USER [{name}] WITHOUT LOGIN")
    cursor.execute(f"ALTER ROLE [role_jobs] ADD MEMBER [{name}]")
    connection.commit()
    cursor.execute(f"EXECUTE AS USER = '{name}'")
    try:
        yield
    finally:
        with contextlib.suppress(pyodbc.Error):
            connection.rollback()
        connection.cursor().execute("REVERT")
        cursor.execute(f"ALTER ROLE [role_jobs] DROP MEMBER [{name}]")
        cursor.execute(f"DROP USER [{name}]")
        connection.commit()


def run_job(connection, fitter=None, force=False):
    with as_role_jobs(connection):
        connection.cursor().execute("SET LOCK_TIMEOUT 30000")
        return baseline_job.run(connection, fitter or Fake(), force=force)


def rows(connection, sql, *params):
    return [tuple(r) for r in connection.cursor().execute(sql, *params).fetchall()]


# ----------------------------------------------------------------------------- reading


def test_the_14_series_come_from_the_database_and_equal_a_direct_query(db):
    as_of, history, forecast, series = baseline_job.load_inputs(db)
    assert as_of == date(2026, 9, 30) and len(history) == 24 and history[-1] == as_of
    assert len(forecast) == 12 and forecast[0] > as_of
    # subscription revenue by region (4), usage and services revenue company-wide (2), 8 non-payroll cost accounts company-wide
    assert len(series) == 14
    assert len({k.split(":")[0] for k in series}) == 11
    assert sum(k.startswith("4010:") for k in series) == 4 and all(k.endswith(":All regions") for k in series if not k.startswith("4010:"))
    # an independent query: one row per account, region and month, no joins on Date, summed in Python
    direct: dict[tuple[str, str, int], float] = {}
    for code, region, key, amount in rows(
        db,
        "SELECT a.AccountCode, r.Region, f.DateKey, f.Amount FROM demo.Financials f, demo.Account a, demo.Region r "
        "WHERE a.AccountKey = f.AccountKey AND r.RegionKey = f.RegionKey AND f.ScenarioKey = 1 AND (a.IsRevenue = 1 OR a.CostType = 'Non-Payroll')",  # noqa: E501
    ):
        direct[(code, region, key)] = direct.get((code, region, key), 0.0) + float(amount)
        direct[(code, "All regions", key)] = direct.get((code, "All regions", key), 0.0) + float(amount)  # the company-wide sum
    keys = [d.year * 10000 + d.month * 100 + d.day for d in history]
    for series_key, values in series.items():
        code, region = series_key.split(":")
        assert values == pytest.approx([direct.get((code, region, k), 0.0) for k in keys], abs=0.005), series_key


# ----------------------------------------------------------------------------- writing


def test_a_run_as_role_jobs_writes_70_rows_and_a_job_run(db):
    result = run_job(db)
    assert not result["skipped"] and result["series"] == 14 and result["rows"] == 70
    assert rows(
        db, "SELECT COUNT(*), COUNT(DISTINCT RunBatchId), COUNT(DISTINCT SeriesKey), COUNT(DISTINCT InputHash) FROM [plan].ModelRun"
    )[0] == (70, 1, 14, 1)
    assert (
        rows(
            db, "SELECT COUNT(*) FROM [plan].ModelRun WHERE AsOfDate = '2026-09-30' AND HistoryMonths = 24 AND LibraryVersion = 'fake 1.0'"
        )[0][0]
        == 70
    )
    status, message = rows(db, "SELECT TOP 1 [Status], Message FROM app.JobRun WHERE JobName = N'baseline' ORDER BY JobRunId DESC")[0]
    assert status == "Succeeded" and "14 series x 5 methods" in message
    # one selected method per series, and it is the one with the lowest WAPE
    assert (
        rows(
            db, "SELECT COUNT(*) FROM (SELECT SeriesKey FROM [plan].ModelRun GROUP BY SeriesKey HAVING SUM(CAST(IsSelected AS INT)) <> 1) x"
        )[0][0]
        == 0
    )
    assert (
        rows(
            db,
            "SELECT COUNT(*) FROM [plan].ModelRun s WHERE s.IsSelected = 1 AND s.WAPE > (SELECT MIN(x.WAPE) FROM [plan].ModelRun x WHERE x.SeriesKey = s.SeriesKey)",  # noqa: E501
        )[0][0]
        == 0
    )


def test_the_stored_json_has_6_test_months_and_12_forecast_months_with_a_band(db):
    run_job(db)
    for backtest, forecast in rows(db, "SELECT TOP 20 BacktestJson, ForecastJson FROM [plan].ModelRun"):
        b, f = json.loads(backtest), json.loads(forecast)
        assert len(b["months"]) == len(b["actual"]) == len(b["forecast"]) == 6
        assert len(f["months"]) == len(f["forecast"]) == len(f["lo80"]) == len(f["hi80"]) == 12
        assert b["months"][-1] == "2026-09-30" and f["months"][0] == "2026-10-31"


def result_sets(connection, sql):
    cursor = connection.cursor()
    cursor.execute(sql)
    out = []
    while True:
        if cursor.description:
            out.append([tuple(r) for r in cursor.fetchall()])
        if not cursor.nextset():
            return out


def test_the_sql_check_of_fs13_passes_after_a_run_and_fails_without_one(db):
    sql = SQL_CHECK.read_text(encoding="utf-8")
    checks = result_sets(db, sql)[0]
    assert checks[0][3] == "FAIL"  # nothing was run yet: "a run exists" fails
    run_job(db)
    checks, information, fallbacks = result_sets(db, sql)
    assert len(checks) == 15
    failed = [c for c in checks if c[3] != "PASS"]
    assert not failed, failed
    assert len(information) == 5 and fallbacks == []  # one row per method; the fake fitter has no fallbacks


# ----------------------------------------------------------------------------- the rules of the job


def test_an_unchanged_night_writes_nothing_and_force_writes_a_new_batch(db):
    run_job(db)
    second = run_job(db)
    assert second["skipped"] and "unchanged" in second["message"]
    assert rows(db, "SELECT COUNT(*) FROM [plan].ModelRun")[0][0] == 70
    third = run_job(db, force=True)
    assert not third["skipped"] and rows(db, "SELECT COUNT(DISTINCT RunBatchId) FROM [plan].ModelRun")[0][0] == 2


def test_a_change_in_the_history_or_the_library_is_a_new_run(db):
    run_job(db)
    again = run_job(db, Fake_with_version("fake 2.0"))
    assert not again["skipped"]  # another library version: the numbers may differ


def Fake_with_version(version):  # noqa: N802
    f = Fake()
    f.version = version
    return f


def test_only_the_newest_five_runs_are_kept(db):
    for _ in range(7):
        run_job(db, force=True)
    assert rows(db, "SELECT COUNT(DISTINCT RunBatchId), COUNT(*) FROM [plan].ModelRun")[0] == (5, 350)


def test_a_failing_method_is_flagged_on_all_its_series_with_a_reason(db):
    run_job(db, Fake(fail={"AutoARIMA"}))
    flagged = rows(db, "SELECT COUNT(*), MIN(FallbackMethod), MIN(FallbackReason) FROM [plan].ModelRun WHERE FallbackUsed = 1")[0]
    assert flagged[0] == 14 and flagged[1] == "AutoETS" and "AutoARIMA did not converge" in flagged[2]
    assert rows(db, "SELECT COUNT(DISTINCT Method) FROM [plan].ModelRun WHERE FallbackUsed = 1")[0][0] == 1


def test_a_series_that_cannot_be_fitted_is_skipped_and_named(db):
    class Picky(Fake):
        def fit(self, method, y, horizon, band):
            if abs(y[0] - self.target) < 1e-9:
                raise ValueError("no")
            return super().fit(method, y, horizon, band)

    _, _, _, series = baseline_job.load_inputs(db)
    picky = Picky()
    picky.target = next(iter(series.values()))[0]  # the first month of the first series is its fingerprint
    result = run_job(db, picky)
    skipped_here = 14 - result["series"]
    assert skipped_here >= 1 and "skipped" in result["message"]
    assert rows(db, "SELECT COUNT(DISTINCT SeriesKey) FROM [plan].ModelRun")[0][0] == result["series"]


def test_the_job_refuses_a_second_run_at_the_same_time(db, baseline_cs):
    other = pyodbc.connect(baseline_cs)
    import jobcommon

    try:
        assert jobcommon.take_lock(other, baseline_job.LOCK_NAME)
        with pytest.raises(RuntimeError, match="in progress"):
            run_job(db)
    finally:
        jobcommon.release_lock(other, baseline_job.LOCK_NAME)
        other.close()


# ----------------------------------------------------------------------------- the independent verifier (tools/verify_model_run.py)


def test_the_independent_verifier_passes_a_run_and_catches_a_wrong_number(db):
    import verify_model_run

    run_job(db)
    checks = verify_model_run.verify(db)
    assert len(checks) > 100 and all(c.ok for c in checks), [c for c in checks if not c.ok][:3]
    db.cursor().execute("UPDATE [plan].[ModelRun] SET WAPE = WAPE + 1 WHERE SeriesKey = '4010:EMEA' AND Method = 'Theta'")
    db.commit()
    wrong = [c for c in verify_model_run.verify(db) if not c.ok]
    assert [c.name for c in wrong] == ["Theta: WAPE recomputed from the stored backtest"] or any("WAPE" in c.name for c in wrong)
    assert all(c.series == "4010:EMEA" for c in wrong)
    # and a stored seasonal-naive forecast that is not last year's months
    db.cursor().execute(
        "UPDATE [plan].[ModelRun] SET ForecastJson = REPLACE(ForecastJson, '\"forecast\":[', '\"forecast\":[1,') WHERE SeriesKey = '4020:All regions' AND Method = 'SeasonalNaive'"  # noqa: E501
    )
    db.commit()
    assert any(c.series == "4020:All regions" and not c.ok for c in verify_model_run.verify(db))
