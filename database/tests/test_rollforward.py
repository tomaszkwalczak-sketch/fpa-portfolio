"""DB-05, DB-15 and DB-18: the monthly roll-forward job, tested on a throw-away database FinanceHub_roll.

The database is built in the seed state (migrations + seed files + samples, tools/build_seed_db.py), rolled forward by the real job
code, and dropped at the end. FinanceHub and FinanceHub_seed are never rolled by a test. One module-scoped fixture does the rolls
(to 2026-10, again to 2026-10, then to 2026-12) and records what the tests need; each test checks one requirement.
"""

import datetime as dt
import hashlib
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
import seedlib
from conftest import fetch_all

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip this module
pytestmark = pytest.mark.db

HERE = Path(__file__).resolve().parent
DATABASE_DIR = HERE.parent
ROLL_DB = "FinanceHub_roll"
SEED_AS_OF = 20260930
FIRST, LAST = dt.date(2026, 10, 31), dt.date(2026, 12, 31)
PK = {**seedlib.LEGACY_TABLES, **seedlib.DERIVED_TABLES}
FACTS = ("Financials", "RecurringRevenue", "Headcount", "CashFlow")


# ----------------------------------------------------------------------------------------------------------- helpers
def table_hash(conn, table, where="", *params):
    order = ", ".join(PK[table])
    rows = fetch_all(conn, f"SELECT * FROM demo.[{table}] {where} ORDER BY {order}", *params)
    digest = hashlib.sha256()
    for row in rows:
        digest.update(("|".join(seedlib.to_text(v) for v in row) + "\n").encode())
    return len(rows), digest.hexdigest()


def history_hash(conn):
    """Everything up to the seed as-of that a roll must never change: Actual and Budget facts, derived history, dimensions, FX, Date
    (without PeriodType, which moves by design)."""
    out = {}
    for table in FACTS:
        out[table] = table_hash(conn, table, "WHERE DateKey <= ? AND ScenarioKey IN (1, 2)", SEED_AS_OF)
    for table in ("Capex", "WorkingCapital", "Pipeline"):
        out[table] = table_hash(conn, table, "WHERE DateKey <= ?", SEED_AS_OF)
    out["FxRate"] = table_hash(conn, "FxRate", "WHERE DateKey <= ?", 20270930)
    for table in ("Scenario", "Department", "Account", "Region", "Product", "CustomerSegment", "ProfitAndLossLine"):
        out[table] = table_hash(conn, table)
    rows = fetch_all(conn, "SELECT DateKey, [Date], [Year], Quarter, YearQuarter, YearQuarterSort, MonthNumber, MonthName, MonthShort, "
                           "YearMonth, YearMonthSort, DayOfMonth, IsMonthEnd FROM demo.[Date] WHERE DateKey <= 20270930 ORDER BY DateKey")
    out["Date"] = (len(rows), hashlib.sha256(repr([tuple(str(v) for v in r) for r in rows]).encode()).hexdigest())
    return out


def full_hash(conn):
    """Every row of every demo table plus the published versions: an idempotent second run must leave all of it identical."""
    out = {t: table_hash(conn, t) for t in PK}
    rows = fetch_all(conn, "SELECT VersionId, VersionName, AsOfDate, [Status], IsOfficial, IsSeed FROM [plan].ForecastVersion ORDER BY VersionId")
    out["versions"] = repr([tuple(str(v) for v in r) for r in rows])
    out["step"] = fetch_all(conn, "SELECT COUNT(*), SUM(Value) FROM [plan].PublishedStepValue")[0]
    return repr(out)


def versions(conn):
    return [tuple(r) for r in fetch_all(
        conn, "SELECT VersionId, VersionName, AsOfDate, [Status], IsOfficial, IsSeed FROM [plan].ForecastVersion ORDER BY VersionId")]


def settings(conn):
    return dict(tuple(r) for r in fetch_all(conn, "SELECT SettingKey, SettingValue FROM [plan].Setting WHERE SettingKey LIKE 'WorkingCapital.%'"))


# ----------------------------------------------------------------------------------------------------------- the rolls
@pytest.fixture(scope="module")
def rolled():
    if not os.environ.get("FINANCEHUB_CONN"):
        pytest.skip("FINANCEHUB_CONN is not set")
    import build_seed_db
    import rollforward

    try:
        conn_string = build_seed_db.ensure(ROLL_DB, rebuild=True)
        conn = pyodbc.connect(conn_string, autocommit=False)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot build {ROLL_DB}: {exc}")
    conn.cursor().execute("SET LOCK_TIMEOUT 30000")
    s: dict = {"conn_string": conn_string}
    try:
        s["history_before"] = history_hash(conn)
        s["versions_before"] = versions(conn)
        s["settings_before"] = settings(conn)
        s["step_before"] = fetch_all(conn, "SELECT VersionId, COUNT(*) FROM [plan].PublishedCashFlow GROUP BY VersionId ORDER BY VersionId")
        meta = rollforward.read_meta(conn.cursor())
        scenarios = rollforward.read_scenarios(conn.cursor())
        window = [seedlib.month_end_key(*seedlib.add_months(2026, 10, i)) for i in range(12)]  # Oct-26 .. Sep-27
        s["scenarios"] = scenarios
        s["pre"] = {name: rollforward.load_months(conn.cursor(), key, window, meta) for name, key in scenarios["cases"].items()}
        s["first"] = rollforward.run(conn, target=FIRST)
        s["history_after_first"] = history_hash(conn)
        s["full_after_first"] = full_hash(conn)
        s["far_after_first"] = {name: rollforward.load_months(conn.cursor(), key, [20271031], meta)[20271031]
                                for name, key in scenarios["cases"].items()}
        s["forecast_keys_after_first"] = {name: [r[0] for r in fetch_all(conn, "SELECT DISTINCT DateKey FROM demo.CashFlow WHERE ScenarioKey = ? ORDER BY DateKey", key)]
                                          for name, key in scenarios["cases"].items()}
        s["as_of_after_first"] = fetch_all(conn, "SELECT ActualsThrough FROM demo.SyntheticDataNotice")[0][0]
        s["versions_after_first"] = versions(conn)
        s["settings_after_first"] = settings(conn)
        s["second"] = rollforward.run(conn, target=FIRST)
        s["full_after_second"] = full_hash(conn)
        s["third"] = rollforward.run(conn, target=LAST)
        s["history_after_third"] = history_hash(conn)
        yield s
    finally:
        conn.close()
        build_seed_db.drop_database(ROLL_DB)


@pytest.fixture
def roll_conn(rolled):
    connection = pyodbc.connect(rolled["conn_string"], autocommit=False)
    connection.cursor().execute("SET LOCK_TIMEOUT 30000")
    yield connection
    connection.close()


# ----------------------------------------------------------------------------------------------------------- DB-05
def test_db05_history_is_identical_after_appending_months(rolled):
    """Actual and Budget facts, derived history, dimensions, FX and the Date table up to the seed as-of are byte-identical
    after the first roll and after two more months: history is never regenerated."""
    assert rolled["history_after_first"] == rolled["history_before"]
    assert rolled["history_after_third"] == rolled["history_before"]
    assert all(rows > 0 for rows, _ in rolled["history_before"].values())


# ----------------------------------------------------------------------------------------------------------- DB-15
def test_db15_the_as_of_month_moves_and_the_calendar_follows(rolled, roll_conn):
    assert rolled["first"]["as_of_before"] == "2026-09-30" and rolled["first"]["as_of_after"] == "2026-10-31"
    assert [m["month"] for m in rolled["first"]["months"]] == ["2026-10-31"]
    assert rolled["as_of_after_first"] == FIRST
    assert [m["month"] for m in rolled["third"]["months"]] == ["2026-11-30", "2026-12-31"]
    assert fetch_all(roll_conn, "SELECT ActualsThrough FROM demo.SyntheticDataNotice")[0][0] == LAST
    bad = fetch_all(roll_conn, "SELECT COUNT(*) FROM demo.[Date] WHERE ([Date] <= ? AND PeriodType <> 'Actual') OR ([Date] > ? AND PeriodType <> 'Forecast')",
                    LAST, LAST)[0][0]
    assert bad == 0
    assert fetch_all(roll_conn, "SELECT MAX([Date]) FROM demo.[Date]")[0][0] == dt.date(2027, 12, 31), "Date keeps running 12 months past the as-of"
    actual_months = [r[0] for r in fetch_all(roll_conn, "SELECT DISTINCT f.DateKey FROM demo.Financials f JOIN demo.Scenario s "
                                                        "ON s.ScenarioKey = f.ScenarioKey AND s.ScenarioType = 'Actual' ORDER BY 1")]
    assert actual_months[-3:] == [20261031, 20261130, 20261231] and len(actual_months) == 27


def test_db15_running_again_for_the_same_month_changes_nothing(rolled, roll_conn):
    assert rolled["second"]["months"] == []
    assert rolled["full_after_second"] == rolled["full_after_first"], "every demo row and every version is identical"
    runs = fetch_all(roll_conn, "SELECT [Status], Message FROM app.JobRun WHERE JobName = 'rollforward' ORDER BY JobRunId")
    assert [r[0] for r in runs] == ["Succeeded"] * 3, "every run writes an app.JobRun row"
    assert "nothing to roll" in runs[1][1] and "2026-10" in runs[0][1] and "2026-11" in runs[2][1]


def test_db15_published_versions_survive_with_their_keys(rolled, roll_conn):
    seed_versions = [v for v in rolled["versions_before"] if v[5] == 1]
    assert len(seed_versions) == 3
    now = versions(roll_conn)
    for version in rolled["versions_before"]:
        assert version in now, "the same VersionId, name, as-of and status"
    keys = {r[0] for r in fetch_all(roll_conn, "SELECT ScenarioKey FROM rpt.Scenario WHERE ScenarioType = 'Version'")}
    assert {1000 + v[0] for v in rolled["versions_before"]} <= keys
    rows = [tuple(r) for r in fetch_all(roll_conn, "SELECT VersionId, COUNT(*) FROM [plan].PublishedCashFlow GROUP BY VersionId ORDER BY VersionId")]
    assert [r for r in rows if r[0] in {v[0] for v in rolled["versions_before"]}] == [tuple(r) for r in rolled["step_before"]]


def test_db15_working_capital_settings_are_recomputed(rolled, roll_conn):
    import load_settings

    now = settings(roll_conn)
    assert now != rolled["settings_before"], "the last 12 months moved, so the derived values moved"
    recomputed = {s["key"]: s["value"] for s in load_settings.derived_settings(roll_conn.cursor())}
    assert {k: now[k] for k in recomputed} == recomputed, "stored values are exactly what the current data gives"
    assert rolled["settings_after_first"] != rolled["settings_before"]


def test_db15_each_forecast_case_keeps_covering_the_12_months_after_the_as_of_month(rolled, roll_conn):
    expected_first = [seedlib.month_end_key(*seedlib.add_months(2026, 11, i)) for i in range(12)]  # Nov-26 .. Oct-27
    assert rolled["forecast_keys_after_first"] == {name: expected_first for name in ("Base", "Upside", "Downside")}
    assert 20261031 not in expected_first, "the rolled month left the forecast"
    for name, key in rolled["scenarios"]["cases"].items():
        keys = [r[0] for r in fetch_all(roll_conn, "SELECT DISTINCT DateKey FROM demo.CashFlow WHERE ScenarioKey = ? ORDER BY DateKey", key)]
        assert keys == [seedlib.month_end_key(*seedlib.add_months(2027, 1, i)) for i in range(12)], name  # Jan-27 .. Dec-27
        opening = fetch_all(roll_conn, "SELECT SUM(OpeningARR) FROM demo.RecurringRevenue WHERE ScenarioKey = ? AND DateKey = ?", key, keys[0])[0][0]
        closing = fetch_all(roll_conn, "SELECT SUM(ClosingARR) FROM demo.RecurringRevenue WHERE ScenarioKey = 1 AND DateKey = ?", 20261231)[0][0]
        assert opening == closing, f"{name} starts from the new actual closing ARR"
        cash = fetch_all(roll_conn, "SELECT OpeningCash FROM demo.CashFlow WHERE ScenarioKey = ? AND DateKey = ?", key, keys[0])[0][0]
        assert cash == fetch_all(roll_conn, "SELECT ClosingCash FROM demo.CashFlow WHERE ScenarioKey = 1 AND DateKey = 20261231")[0][0]


def test_db15_the_far_end_month_is_built_from_the_case_row_read_before_the_rolled_month_was_removed(rolled):
    """Oct-27 of every case = that case's Oct-26 row from BEFORE the roll (it no longer exists afterwards), scaled by the growth of the
    opening ARR. The test uses only the pre-roll rows and the post-roll Oct-27 opening ARR."""
    import rolllib as rl

    for name in ("Base", "Upside", "Downside"):
        before, far = rolled["pre"][name][20261031], rolled["far_after_first"][name]
        for cell, arr in far.arr.items():
            ratio = arr.open / before.arr[cell].open
            for field in ("new", "exp", "con", "churn"):
                assert getattr(arr, field) == rl.whole(getattr(before.arr[cell], field) * ratio), (name, cell, field)


def test_db15_the_roll_forward_makes_no_version_and_accuracy_follows_the_new_actuals(rolled, roll_conn):
    """Since milestone 4.7 the official version of a new as-of month is made by job-official
    (apps/forecast-studio/tests/test_official_job.py), so three rolled months leave the versions as they were."""
    assert versions(roll_conn) == rolled["versions_before"]
    assert "published" not in rolled["first"]
    # ForecastAccuracy has a row per metric for every forecast month that is now actual
    for version_id, version_as_of in fetch_all(roll_conn, "SELECT VersionId, AsOfDate FROM [plan].ForecastVersion WHERE IsOfficial = 1"):
        now_actual = fetch_all(roll_conn, "SELECT COUNT(*) FROM [plan].PublishedCashFlow WHERE VersionId = ? AND DateKey <= 20261231", version_id)[0][0]
        rows = fetch_all(roll_conn, "SELECT COUNT(*) FROM rpt.ForecastAccuracy WHERE ScenarioKey = ?", 1000 + version_id)[0][0]
        assert rows == 3 * now_actual, f"version {version_id} (as-of {version_as_of})"
    assert fetch_all(roll_conn, "SELECT COUNT(*) FROM rpt.ForecastAccuracy WHERE DateKey = 20261031 AND Metric = 'Revenue'")[0][0] >= 3


def test_db15_a_second_run_at_the_same_time_stops_and_is_recorded(rolled, roll_conn):
    import jobcommon
    import rollforward

    other = pyodbc.connect(rolled["conn_string"], autocommit=False)
    try:
        assert jobcommon.take_lock(other, rollforward.LOCK_NAME)
        with pytest.raises(rollforward.RollError, match="another roll-forward"):
            rollforward.run(roll_conn, target=LAST)
        jobcommon.release_lock(other, rollforward.LOCK_NAME)
    finally:
        other.close()
    last = fetch_all(roll_conn, "SELECT TOP 1 [Status], Message FROM app.JobRun WHERE JobName = 'rollforward' ORDER BY JobRunId DESC")[0]
    assert last[0] == "Failed" and "Another roll-forward" in last[1]


def test_db06_db07_and_the_contract_hold_on_the_rolled_database(rolled):
    """The accounting checks, the history-table reconciliations, the as-of rules and the contract views, run against the rolled
    database by the same test files that run on FinanceHub."""
    env = dict(os.environ, FINANCEHUB_CONN=rolled["conn_string"])
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/test_demo_accounting.py", "tests/test_new_tables_db.py", "tests/test_asof.py",
         "tests/test_contract.py", "-q", "--no-header", "-p", "no:cacheprovider"],
        cwd=DATABASE_DIR, env=env, capture_output=True, text=True, timeout=600,
    )
    assert result.returncode == 0, result.stdout[-3000:]
    assert " passed" in result.stdout and "skipped" not in result.stdout


# ----------------------------------------------------------------------------------------------------------- DB-18
def test_db18_the_fy27_budget_exists_and_is_three_to_five_percent_above_base(rolled, roll_conn, seed_conn):
    fy27 = [seedlib.month_end_key(*seedlib.add_months(2026, 10, i)) for i in range(12)]
    for table in FACTS:
        months = [r[0] for r in fetch_all(roll_conn, f"SELECT DISTINCT DateKey FROM demo.[{table}] WHERE ScenarioKey = 2 AND DateKey > ? ORDER BY 1", SEED_AS_OF)]
        assert months == fy27, table
    assert rolled["first"]["months"][0]["budget"]["fiscal_year"] == 2027
    assert all(m["budget"] is None for m in rolled["third"]["months"]), "no second budget when the year already has one"

    def total(conn, scenario, revenue):
        return fetch_all(conn, "SELECT SUM(f.Amount) FROM demo.Financials f JOIN demo.Account a ON a.AccountKey = f.AccountKey AND a.IsRevenue = ? "
                               "WHERE f.ScenarioKey = ? AND f.DateKey BETWEEN 20261001 AND 20270930", int(revenue), scenario)[0][0]

    base = {True: total(seed_conn, 3, True), False: total(seed_conn, 3, False)}  # the system Base before any roll
    stretch = total(roll_conn, 2, True) / base[True] - 1
    cost_gap = total(roll_conn, 2, False) / base[False] - 1
    assert Decimal("0.03") <= stretch <= Decimal("0.05"), f"revenue stretch {stretch:.2%}"
    assert abs(cost_gap) <= Decimal("0.03"), f"costs {cost_gap:+.2%} against Base"
    heads = fetch_all(roll_conn, "SELECT DateKey, DepartmentKey, Headcount FROM demo.Headcount WHERE ScenarioKey = 2 AND DateKey > ? ORDER BY 1, 2", SEED_AS_OF)
    base_heads = fetch_all(seed_conn, "SELECT DateKey, DepartmentKey, Headcount FROM demo.Headcount WHERE ScenarioKey = 3 ORDER BY 1, 2")
    assert [tuple(r) for r in heads] == [tuple(r) for r in base_heads], "budget headcount follows Base"
    assert fetch_all(roll_conn, "SELECT OpeningARR FROM demo.RecurringRevenue WHERE ScenarioKey = 2 AND DateKey = 20261031 AND RegionKey = 1 "
                                "AND ProductKey = 1 AND SegmentKey = 1")[0][0] == fetch_all(
        roll_conn, "SELECT ClosingARR FROM demo.RecurringRevenue WHERE ScenarioKey = 2 AND DateKey = 20260930 AND RegionKey = 1 "
                   "AND ProductKey = 1 AND SegmentKey = 1")[0][0], "continues the existing Budget chain"


def test_db18_creating_the_budget_twice_changes_nothing(rolled, roll_conn):
    import rollforward

    before = full_hash(roll_conn)
    cursor = roll_conn.cursor()
    meta = rollforward.read_meta(cursor)
    window = [seedlib.month_end_key(*seedlib.add_months(2026, 10, i)) for i in range(12)]
    again = rollforward.ensure_budget(cursor, 20261028, dt.date(2026, 10, 31), window, {}, rolled["scenarios"]["Budget"], meta)
    roll_conn.commit()
    assert again is None, "the Budget exists, so nothing is created"
    assert full_hash(roll_conn) == before


# ----------------------------------------------------------------------------------------------------------- --reload protection
def test_reload_refuses_when_the_database_has_months_after_the_seed_as_of(rolled, roll_conn, monkeypatch, capsys):
    import load_seed

    before = full_hash(roll_conn)
    monkeypatch.setenv("FINANCEHUB_CONN", rolled["conn_string"])
    assert load_seed.main(["--reload"]) == 1
    message = capsys.readouterr().err
    assert "Refusing to reload" in message
    for month in ("20261031", "20261130", "20261231"):
        assert month in message, "it names the months it found"
    assert full_hash(roll_conn) == before, "nothing was changed"
