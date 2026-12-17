"""job-official (milestone 4.7) on a throw-away database FinanceHub_official: seed state, rolled to 2026-10 by the real roll-forward
(which no longer makes an official version), with a baseline run written by the real baseline job (a fake fitter), dropped afterwards.

The job runs as a temporary user WITHOUT LOGIN in role_jobs only (what `id-jobs` is in Azure). What it publishes is compared with the
engine and read back from the rpt views that Power BI reads.
"""

import contextlib
import json
import os
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for folder in ("database/tools", "database/jobs", "database/seed", "apps/forecast-studio/jobs/baseline"):
    sys.path.insert(0, str(ROOT / folder))
from test_baseline_job_db import as_role_jobs, rows  # noqa: E402
from test_baselinelib import Fake  # noqa: E402

from app import case_sync, official_job  # noqa: E402
from engine import ENGINE_VERSION, calculate  # noqa: E402

pyodbc = pytest.importorskip("pyodbc")
pytestmark = pytest.mark.db

DB = "FinanceHub_official"
# what the first official version of the current engine says when the last one came from the old sample engine
ALL_CHANGES = (
    "Official monthly forecast: statistical baseline + driver assumptions. Method change: price increase on January renewals only; "
    "hiring keeps fractions of people; customer collection from measured days."
)
AS_OF = date(2026, 10, 31)
FIRST_OF_NOVEMBER = date(2026, 11, 1)


@pytest.fixture(scope="module")
def official_db():
    if not os.environ.get("FINANCEHUB_CONN"):
        pytest.skip("FINANCEHUB_CONN is not set")
    import baseline_job
    import build_seed_db
    import rollforward

    try:
        conn_string = build_seed_db.ensure(DB, rebuild=True)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot build {DB}: {exc}")
    conn = pyodbc.connect(conn_string, autocommit=False)
    try:
        conn.cursor().execute("SET LOCK_TIMEOUT 30000")
        rollforward.run(conn, target=AS_OF)
        with as_role_jobs(conn):
            baseline_job.run(conn, Fake())
        yield conn
    finally:
        conn.close()
        build_seed_db.drop_database(DB)


@pytest.fixture
def db(official_db):
    """Whatever a test publishes is removed again (as the owner), so every test starts after the roll with no version for it."""
    seed = official_db.cursor().execute("SELECT MAX(VersionId) FROM [plan].ForecastVersion WHERE IsSeed = 1").fetchone()[0]

    def clean():
        official_db.rollback()
        cursor = official_db.cursor()
        for (version_id,) in cursor.execute("SELECT VersionId FROM [plan].ForecastVersion WHERE VersionId > ?", seed).fetchall():
            cursor.execute("EXEC [plan].usp_RemovePublishedRows @VersionId = ?", version_id)
            cursor.execute("DELETE FROM [plan].DriverSet WHERE VersionId = ?", version_id)
            cursor.execute("DELETE FROM [plan].ForecastVersion WHERE VersionId = ?", version_id)
        cursor.execute("DELETE FROM app.JobRun WHERE JobName = ?", official_job.JOB_NAME)
        official_db.commit()

    clean()
    yield official_db
    clean()


def run(conn, today=FIRST_OF_NOVEMBER):
    with as_role_jobs(conn):
        return official_job.run(conn, today=today)


def official(conn):
    return rows(
        conn,
        "SELECT VersionId, VersionName, [Status], ForecastCase, EngineVersion, PublishedBy, Comment FROM [plan].ForecastVersion "
        "WHERE IsOfficial = 1 AND AsOfDate = ?",
        AS_OF,
    )


def counts(conn):
    return rows(conn, "SELECT (SELECT COUNT(*) FROM [plan].ForecastVersion), (SELECT COUNT(*) FROM [plan].PublishedFinancials)")[0]


def job_runs(conn):
    return rows(conn, "SELECT [Status], Message FROM app.JobRun WHERE JobName = ? ORDER BY JobRunId", official_job.JOB_NAME)


def test_the_roll_forward_leaves_the_new_month_to_this_job(db):
    assert official(db) == []


def test_it_publishes_what_the_engine_calculates_and_power_bi_reads_the_same(db):
    message = run(db)
    assert message.startswith("published FC Nov-26: revenue ")
    [(version_id, name, status, case, engine, by, comment)] = official(db)
    assert (name, status, case, engine, by) == ("FC Nov-26", "Published", "Base", ENGINE_VERSION, "System (monthly job)")
    # the first official version of this engine says what changed in the method (Power BI shows the comment)
    assert comment == ALL_CHANGES
    assert job_runs(db) == [("Succeeded", message)]

    inputs = official_job.load_inputs(db)
    result = calculate(inputs.history, inputs.drivers, [], inputs.settings, "base")
    key = 1000 + version_id
    assert rows(db, "SELECT Scenario, IsOfficial, ScenarioType FROM rpt.Scenario WHERE ScenarioKey = ?", key) == [
        ("FC Nov-26", True, "Version")
    ]

    pl = {
        (code, month): float(amount)
        for code, month, amount in rows(
            db,
            "SELECT a.AccountCode, d.[Date], SUM(f.Amount) FROM rpt.Financials f JOIN rpt.Account a ON a.AccountKey = f.AccountKey "
            "JOIN rpt.[Date] d ON d.DateKey = f.DateKey WHERE f.ScenarioKey = ? GROUP BY a.AccountCode, d.[Date]",
            key,
        )
    }
    for account in inputs.history.dims.accounts:
        for m, month in enumerate(inputs.history.months):
            assert pl.get((account.code, month), 0.0) == pytest.approx(result.pl[account.code][m], abs=0.02), (account.code, month)

    cash = rows(
        db, "SELECT EBITDA, InterestIncome, FreeCashFlow, ClosingCash FROM rpt.CashFlow WHERE ScenarioKey = ? ORDER BY DateKey", key
    )
    assert sum(float(r[0]) for r in cash) == pytest.approx(sum(result.ebitda), abs=1)
    assert float(cash[-1][3]) == pytest.approx(result.cash.close[11], abs=0.01)
    assert sum(float(r[2]) for r in cash) == pytest.approx(sum(result.cash.net), abs=1)  # with interest
    assert sum(float(r[2] - r[1]) for r in cash) == pytest.approx(sum(result.cash.fcf), abs=1)  # before interest, as the app shows

    last = int(inputs.history.months[-1].strftime("%Y%m%d"))
    arr = rows(db, "SELECT SUM(ClosingARR) FROM rpt.RecurringRevenue WHERE ScenarioKey = ? AND DateKey = ?", key, last)[0][0]
    assert float(arr) == pytest.approx(result.kpis.arr_end, abs=1)
    flows = rows(
        db,
        "SELECT SUM(NewBusinessARR), SUM(ExpansionARR), SUM(ContractionARR), SUM(ChurnedARR) FROM rpt.RecurringRevenue "
        "WHERE ScenarioKey = ?",
        key,
    )[0]
    bridge = result.operating.bridge
    expected = [sum(bridge["nb"]), sum(bridge["exp"]) + sum(bridge["up"]), sum(bridge["con"]), sum(bridge["churn"])]
    assert [float(v) for v in flows] == pytest.approx(expected, abs=1)
    heads = rows(db, "SELECT SUM(Headcount) FROM rpt.Headcount WHERE ScenarioKey = ? AND DateKey = ?", key, last)[0][0]
    assert heads == int(result.operating.hc_total[11] + 0.5)

    steps = {
        (step, metric): float(value)
        for step, metric, value in rows(
            db, "SELECT Step, Metric, SUM(Value) FROM [plan].PublishedStepValue WHERE VersionId = ? GROUP BY Step, Metric", version_id
        )
    }
    assert len(steps) == 12  # 4 steps x 3 metrics
    assert steps[("DriversOnly", "Revenue")] == steps[("Final", "Revenue")] == pytest.approx(sum(result.revenue), abs=1)
    assert steps[("Naive", "Revenue")] == pytest.approx(12 * sum(inputs.actuals.pl[c][11] for c in ("4010", "4020", "4030")), abs=1)
    assert rows(db, "SELECT ScenarioId FROM [plan].DriverSet WHERE VersionId = ?", version_id) == [("base",)]


def test_a_second_run_changes_nothing(db):
    run(db)
    before = counts(db)
    assert run(db).startswith("FC Nov-26 is already published; nothing to do; forecast cases: already equal to the engine")
    assert counts(db) == before


def test_it_waits_for_the_roll_forward_and_fails_when_the_month_is_overdue(db):
    before = counts(db)
    assert run(db, today=date(2026, 12, 1)).startswith("waiting: the roll-forward has not closed Nov 2026 yet; forecast cases")
    with pytest.raises(official_job.JobError, match="overdue: the roll-forward has not closed Nov 2026"):
        run(db, today=date(2026, 12, 3))
    assert [r[0] for r in job_runs(db)] == ["Succeeded", "Failed"]
    assert counts(db) == before


def test_it_waits_for_the_statistical_baseline(db, monkeypatch):
    monkeypatch.setattr(official_job.baseline, "load_model_run", lambda *args: None)
    assert run(db).startswith("waiting: no statistical baseline for Oct 2026 yet; forecast cases")
    with pytest.raises(official_job.JobError, match="overdue: no statistical baseline"):
        run(db, today=date(2026, 11, 3))
    assert official(db) == []


def test_a_refused_publish_leaves_nothing_behind(db, monkeypatch):
    real = official_job.payload.build

    def wrong_total(*args, **kwargs):
        out = real(*args, **kwargs)
        out["totals"]["revenue"] += 5
        return out

    monkeypatch.setattr(official_job.payload, "build", wrong_total)
    before = counts(db)
    with pytest.raises(pyodbc.Error, match="50018"):
        run(db)
    assert counts(db) == before and official(db) == []
    assert job_runs(db)[-1][0] == "Failed"


def test_an_unfinished_official_row_is_reused(db):
    db.cursor().execute(
        "INSERT INTO [plan].ForecastVersion (VersionName, AsOfDate, [Status], ForecastCase, IsOfficial, Comment) "
        "VALUES (N'FC Nov-26', ?, N'Draft', N'Base', 1, ?)",
        AS_OF,
        official_job.COMMENT,
    )
    db.commit()
    version_id = official(db)[0][0]
    run(db)
    assert [(r[0], r[2]) for r in official(db)] == [(version_id, "Published")]


def test_before_its_first_version_a_quiet_day_is_a_rehearsal_that_keeps_nothing(db):
    import sample_engine

    # the month already has an official version of another engine, as Azure has FC Dec-26 today
    cursor = db.cursor()
    cursor.execute(
        "SET NOCOUNT ON; INSERT INTO [plan].ForecastVersion (VersionName, AsOfDate, [Status], ForecastCase, IsOfficial) "
        "VALUES (N'FC Nov-26', ?, N'Draft', N'Base', 1)",
        AS_OF,
    )
    version_id = official(db)[0][0]
    history = sample_engine.load_history(db.cursor(), 20261031)
    cursor.execute(
        "EXEC [plan].usp_PublishVersion @VersionId = ?, @SessionId = NULL, @PayloadJson = ?, @PublishedBy = N'test'",
        version_id,
        json.dumps(sample_engine.build_payload(history, version_id, "Base", 0.0)),
    )
    cursor.fetchall()
    db.commit()
    before = counts(db)
    message = run(db)
    assert message.startswith("FC Nov-26 is already published; nothing to do; rehearsal passed, nothing kept: revenue ")
    assert counts(db) == before


def test_only_the_first_version_of_an_engine_names_the_method_change(db, monkeypatch):
    assert official_job.official_comment(db) == ALL_CHANGES  # the last official version was made by the old sample engine: every change
    assert len(official_job.official_comment(db)) <= 200  # the column
    run(db)
    assert official_job.official_comment(db) == official_job.COMMENT  # this engine has made one: the next month says nothing new
    monkeypatch.setattr(official_job, "METHOD_CHANGES", {})
    assert official_job.official_comment(db) == official_job.COMMENT


def test_the_comment_names_only_the_changes_since_the_last_official_version(db):
    db.cursor().execute("UPDATE [plan].[ForecastVersion] SET EngineVersion = N'1.1.0' WHERE IsOfficial = 1")
    db.commit()
    assert official_job.official_comment(db) == (
        f"{official_job.COMMENT}. Method change: hiring keeps fractions of people; customer collection from measured days."
    )


def test_every_method_change_fits_the_comment_column_together():
    everything = f"{official_job.COMMENT}. Method change: {'; '.join(official_job.METHOD_CHANGES.values())}."
    assert len(everything) <= 200
    assert everything == ALL_CHANGES


def test_a_second_run_at_the_same_time_stops(db):
    import build_seed_db

    with contextlib.closing(pyodbc.connect(build_seed_db.conn_string_for(DB), autocommit=True)) as other:
        other.cursor().execute(
            "EXEC sys.sp_getapplock @Resource = ?, @LockMode = N'Exclusive', @LockOwner = N'Session'", official_job.LOCK_NAME
        )
        try:
            with pytest.raises(official_job.JobError, match="another official-version run"):
                run(db)
        finally:  # a closed connection can stay open in the driver's pool, and with it the lock
            other.cursor().execute("EXEC sys.sp_releaseapplock @Resource = ?, @LockOwner = N'Session'", official_job.LOCK_NAME)
    assert official(db) == []


def test_the_official_comment_is_the_one_of_every_official_version(db):
    import load_samples

    assert official_job.COMMENT == load_samples.OFFICIAL_COMMENT


# ---- milestone 5.0: one forecast source. The system cases in demo (Base, Upside, Downside) are written from the engine ----


def demo_pl(conn, key):
    return {
        (code, month): float(amount)
        for code, month, amount in rows(
            conn,
            "SELECT a.AccountCode, d.[Date], SUM(f.Amount) FROM rpt.Financials f JOIN rpt.Account a ON a.AccountKey = f.AccountKey "
            "JOIN rpt.[Date] d ON d.DateKey = f.DateKey WHERE f.ScenarioKey = ? GROUP BY a.AccountCode, d.[Date]",
            key,
        )
    }


def test_the_system_cases_are_the_engines_cases_in_every_table_power_bi_reads(db):
    for table in case_sync.TABLES:  # whatever an earlier test wrote: start from cases that are missing
        db.cursor().execute(f"DELETE FROM [demo].[{table}] WHERE ScenarioKey IN (3, 4, 5)")
    db.commit()
    message = run(db)
    assert "forecast cases written from the engine: Base (" in message and "Upside (" in message and "Downside (" in message
    inputs = official_job.load_inputs(db)
    for scenario_id, key in case_sync.CASE_KEYS.items():
        result = calculate(inputs.history, case_sync.case_drivers(inputs, scenario_id), [], inputs.settings, scenario_id)
        pl = demo_pl(db, key)
        for account in inputs.history.dims.accounts:
            for m, month in enumerate(inputs.history.months):
                expected_amount = result.pl[account.code][m]
                assert pl.get((account.code, month), 0.0) == pytest.approx(expected_amount, abs=0.02), (scenario_id, account.code, month)
        # ARR bridge (net new ARR and NRR read these), cash and headcount
        bridge = result.operating.bridge
        flows = rows(
            db,
            "SELECT SUM(NewBusinessARR), SUM(ExpansionARR), SUM(ContractionARR), SUM(ChurnedARR) "
            "FROM rpt.RecurringRevenue WHERE ScenarioKey = ?",
            key,
        )[0]
        expected = [sum(bridge["nb"]), sum(bridge["exp"]) + sum(bridge["up"]), sum(bridge["con"]), sum(bridge["churn"])]
        assert [float(v) for v in flows] == pytest.approx(expected, abs=1)
        last = int(inputs.history.months[-1].strftime("%Y%m%d"))
        closing_arr = rows(db, "SELECT SUM(ClosingARR) FROM rpt.RecurringRevenue WHERE ScenarioKey = ? AND DateKey = ?", key, last)[0][0]
        assert float(closing_arr) == pytest.approx(result.kpis.arr_end, abs=1)
        assert rows(db, "SELECT SUM(Headcount) FROM rpt.Headcount WHERE ScenarioKey = ? AND DateKey = ?", key, last)[0][0] == int(
            result.operating.hc_total[11] + 0.5
        )
        closing_cash = rows(db, "SELECT ClosingCash FROM rpt.CashFlow WHERE ScenarioKey = ? AND DateKey = ?", key, last)[0][0]
        assert float(closing_cash) == pytest.approx(result.cash.close[11], abs=0.01)
        # the segment split is there (the actual mix of the last 12 months): more than one segment carries ARR in every case
        segments = rows(db, "SELECT COUNT(DISTINCT SegmentKey) FROM rpt.RecurringRevenue WHERE ScenarioKey = ? AND DateKey = ?", key, last)
        assert segments[0][0] > 1
    # the three cases are really three forecasts, and the Downside is the harsh one
    revenue = {k: sum(v for (code, _), v in demo_pl(db, k).items() if code in inputs.history.dims.revenue_accounts) for k in (3, 4, 5)}
    assert revenue[5] < revenue[3] < revenue[4]


def test_the_base_case_is_the_official_version_cell_by_cell(db):
    run(db)
    version_id = official(db)[0][0]
    keys = "DateKey, AccountKey, DepartmentKey, RegionKey, ProductKey, SegmentKey"
    sql = f"SELECT {keys}, Amount FROM rpt.Financials WHERE ScenarioKey = ? ORDER BY {keys}"
    assert rows(db, sql, 3) == rows(db, sql, 1000 + version_id)
    sql = "SELECT * FROM rpt.RecurringRevenue WHERE ScenarioKey = ? ORDER BY DateKey, RegionKey, ProductKey, SegmentKey"
    assert [r[:1] + r[2:] for r in rows(db, sql, 3)] == [r[:1] + r[2:] for r in rows(db, sql, 1000 + version_id)]


def test_a_run_that_finds_the_cases_equal_writes_nothing(db, monkeypatch):
    run(db)

    def never(*args, **kwargs):
        raise AssertionError("the cases were written although they equal the engine")

    monkeypatch.setattr(case_sync, "_replace", never)
    assert "forecast cases: already equal to the engine, nothing written" in run(db)


def test_only_a_case_that_differs_is_written(db):
    run(db)
    db.cursor().execute(
        "UPDATE TOP (1) [demo].Financials SET Amount = Amount + 1 WHERE ScenarioKey = 4 AND Amount > 0"
    )
    db.commit()
    message = run(db)
    assert "forecast cases written from the engine: Upside (" in message and "Base (" not in message and "Downside (" not in message


def test_a_failing_case_sync_never_blocks_the_publish_but_fails_the_job_loudly(db, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("the sync is broken")

    monkeypatch.setattr(case_sync, "sync", broken)
    with pytest.raises(official_job.JobError, match="the forecast cases were NOT updated: RuntimeError: the sync is broken"):
        run(db)
    [(version_id, name, status, *_)] = official(db)  # published and committed all the same
    assert (name, status) == ("FC Nov-26", "Published")
    assert rows(db, "SELECT COUNT(*) FROM rpt.Financials WHERE ScenarioKey = ?", 1000 + version_id)[0][0] > 0
    [(state, message)] = job_runs(db)
    assert state == "Failed" and "published FC Nov-26" in message and "NOT updated" in message


def test_the_sync_keeps_no_throw_away_version_and_leaves_visitor_versions_alone(db):
    run(db)
    versions = rows(db, "SELECT COUNT(*) FROM [plan].ForecastVersion")[0][0]
    run(db)
    assert rows(db, "SELECT COUNT(*) FROM [plan].ForecastVersion")[0][0] == versions
    assert rows(db, "SELECT COUNT(*) FROM [plan].ForecastVersion WHERE VersionName = N'Case sync'")[0][0] == 0


def test_the_roll_forward_re_bases_cases_that_came_from_the_engine_and_the_next_sync_replaces_them(db):
    """Last in the file: it moves the throw-away database on to November. On the 1st the roll (03:00 UTC) re-bases the engine's cases of
    the old month; the sync of job-official (05:00 UTC) replaces them with the engine's cases of the new month, before Power BI's first
    refresh (07:00 UTC)."""
    import rollforward

    run(db)
    rollforward.run(db, target=date(2026, 11, 30))
    for key in (3, 4, 5):  # the window moved on by one month and kept its shape
        months = rows(db, "SELECT COUNT(DISTINCT DateKey), MIN(DateKey), MAX(DateKey) FROM demo.Financials WHERE ScenarioKey = ?", key)[0]
        assert tuple(months) == (12, 20261231, 20271130)
    with as_role_jobs(db):
        results = case_sync.sync(db)
    assert [r.changed for r in results] == [True, True, True]  # the re-based cases are not the engine's cases
    with as_role_jobs(db):
        assert [r.changed for r in case_sync.sync(db)] == [False, False, False]
