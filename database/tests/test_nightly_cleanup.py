"""DB-16: jobs/nightly_cleanup.py, tested on a throw-away database FinanceHub_clean (seed state, dropped afterwards).

The job runs here as a member of role_jobs (a temporary user WITHOUT LOGIN), so the test also proves that role_jobs has every right the
job needs. It must delete visitor invoices older than 30 days or beyond the newest 300, hide visitor versions that are old or above the cap,
remove network hashes, delete old sessions and AI usage, and never touch seed rows.
"""

import contextlib
import datetime as dt
import json
import os
import uuid

import guards
import helpers
import pytest
from conftest import fetch_all

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip this module
pytestmark = pytest.mark.db

CLEAN_DB = "FinanceHub_clean"


@pytest.fixture(scope="module")
def clean_db():
    if not os.environ.get("FINANCEHUB_CONN"):
        pytest.skip("FINANCEHUB_CONN is not set")
    import build_seed_db

    try:
        conn_string = build_seed_db.ensure(CLEAN_DB, rebuild=True)
        connection = pyodbc.connect(conn_string, autocommit=False)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot build {CLEAN_DB}: {exc}")
    try:
        yield connection
    finally:
        connection.close()
        build_seed_db.drop_database(CLEAN_DB)


@pytest.fixture
def db(clean_db):
    helpers.purge(clean_db)
    yield clean_db
    helpers.purge(clean_db)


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


def run_cleanup(connection):
    import nightly_cleanup

    with as_role_jobs(connection):
        connection.cursor().execute("SET LOCK_TIMEOUT 30000")
        return nightly_cleanup.run(connection)


def one(connection, sql, *params):
    return fetch_all(connection, sql, *params)[0][0]


def age_invoice(connection, invoice_id, days):
    with guards.invoice_triggers_disabled(connection) as cursor:  # the posted invoice is protected; this is the scratch database
        cursor.execute("UPDATE ap.Invoice SET CreatedAtUtc = DATEADD(DAY, ?, SYSUTCDATETIME()) WHERE InvoiceId = ?", -days, invoice_id)
    connection.commit()


def set_setting(connection, key, value):
    connection.cursor().execute("UPDATE [plan].Setting SET SettingValue = ? WHERE SettingKey = ?", str(value), key)
    connection.commit()


def seed_counts(connection):
    return (one(connection, "SELECT COUNT(*) FROM ap.Invoice WHERE [Source] = 'Seed'"), one(connection, "SELECT COUNT(*) FROM ap.Vendor WHERE IsSeed = 1"),
            one(connection, "SELECT COUNT(*) FROM [plan].ForecastVersion WHERE IsSeed = 1 AND [Status] = 'Published'"),
            one(connection, "SELECT COUNT(*) FROM ap.JournalEntry je JOIN ap.Invoice i ON i.InvoiceId = je.InvoiceId WHERE i.[Source] = 'Seed'"),
            one(connection, "SELECT COUNT(*) FROM [plan].PublishedFinancials p JOIN [plan].ForecastVersion v ON v.VersionId = p.VersionId WHERE v.IsSeed = 1"))


def test_db16_old_and_surplus_visitor_invoices_go_and_seed_rows_stay(db):
    # the seed invoices are all older than 30 days here, so a wrong cleanup would delete them
    with guards.invoice_triggers_disabled(db) as cursor:
        cursor.execute("UPDATE ap.Invoice SET CreatedAtUtc = DATEADD(DAY, -100, SYSUTCDATETIME()) WHERE [Source] = 'Seed'")
    db.commit()
    before = seed_counts(db)
    assert before[0] == 40 and before[1] == 12 and before[2] == 3

    session = helpers.new_session(db)
    old_draft = helpers.draft_invoice(db, session)
    old_posted = helpers.draft_invoice(db, session)
    if helpers.today_is_in_the_open_period(db):
        helpers.execute(db, "EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = ?", old_posted, session).fetchall()
        db.commit()
    recent = [helpers.draft_invoice(db, session) for _ in range(4)]
    age_invoice(db, old_draft, 40)
    age_invoice(db, old_posted, 31)

    set_setting(db, "Ap.Cleanup.KeepNewest", 2)  # "beyond the newest 300" with a small number: only the 2 newest recent ones survive
    try:
        result = run_cleanup(db)
    finally:
        set_setting(db, "Ap.Cleanup.KeepNewest", 300)
    left = {r[0] for r in fetch_all(db, "SELECT InvoiceId FROM ap.Invoice WHERE InvoiceNumber LIKE 'TEST-%'")}
    assert old_draft not in left and old_posted not in left, "older than 30 days: deleted, posted or not"
    assert left == set(recent[-2:]), "beyond the newest 2: deleted, the 2 newest stay"
    assert result["invoices_deleted"] == 4
    assert seed_counts(db) == before, "seed invoices, vendors, versions, journal entries and published rows are untouched"
    # the journal of a deleted posted invoice is gone with it, and nothing else of the journal moved
    assert one(db, "SELECT COUNT(*) FROM ap.JournalEntry WHERE InvoiceId = ?", old_posted) == 0


def test_db16_old_sessions_and_ai_usage_are_deleted_but_a_session_with_a_published_version_stays(db):
    old_free, old_owner, recent = (helpers.new_session(db) for _ in range(3))
    db.cursor().execute("UPDATE app.Session SET LastSeenAtUtc = DATEADD(DAY, -45, SYSUTCDATETIME()) WHERE SessionId IN (?, ?)", old_free, old_owner)
    version = helpers.draft_version(db, old_owner, "TEST cleanup owner")
    helpers.publish(db, version, old_owner, helpers.payload_for(db, version))
    for session_id, days in ((recent, 1), (recent, 45)):
        db.cursor().execute(
            "INSERT INTO app.AiUsage (SessionId, Feature, Model, InputTokens, OutputTokens, CostUsd, CreatedAtUtc) "
            "VALUES (?, 'test', 'test-model', 10, 5, 0.001, DATEADD(DAY, ?, SYSUTCDATETIME()))", session_id, -days)
    db.commit()
    usage_before = one(db, "SELECT COUNT(*) FROM app.AiUsage")

    result = run_cleanup(db)
    sessions = {str(r[0]).upper() for r in fetch_all(db, "SELECT SessionId FROM app.Session WHERE IpHash = 'test'")}
    assert old_free.upper() not in sessions, "unused session older than 30 days: deleted"
    assert old_owner.upper() in sessions, "kept: it still owns a published version"
    assert recent.upper() in sessions
    assert one(db, "SELECT COUNT(*) FROM app.AiUsage") == usage_before - 1, "only the usage row older than 30 days is deleted"
    assert result["sessions_deleted"] >= 1 and result["ai_usage_deleted"] == 1


def test_db16_old_rate_limit_windows_are_deleted_and_recent_ones_stay(db):
    for key, days in (("test:old", -3), ("test:recent", 0)):
        db.cursor().execute("INSERT INTO app.RateLimit (RateLimitKey, WindowStartUtc, RequestCount) VALUES (?, DATEADD(DAY, ?, SYSUTCDATETIME()), 5)",
                            key, days)
    db.commit()
    result = run_cleanup(db)
    assert result["rate_limits_deleted"] >= 1
    assert one(db, "SELECT COUNT(*) FROM app.RateLimit WHERE RateLimitKey = 'test:old'") == 0, "a window that ended days ago: deleted"
    assert one(db, "SELECT COUNT(*) FROM app.RateLimit WHERE RateLimitKey = 'test:recent'") == 1, "a current window stays"
    db.cursor().execute("DELETE FROM app.RateLimit WHERE RateLimitKey LIKE 'test:%'")
    db.commit()


def test_db16_visitor_versions_above_the_cap_are_archived_but_official_and_seed_versions_never(db):
    sessions = [helpers.new_session(db) for _ in range(3)]
    ids = []
    for index, session in enumerate(sessions):
        version = helpers.draft_version(db, session, f"TEST cleanup cap {index}")
        helpers.publish(db, version, session, helpers.payload_for(db, version))
        db.cursor().execute("UPDATE [plan].ForecastVersion SET PublishedAtUtc = DATEADD(MINUTE, ?, SYSUTCDATETIME()) WHERE VersionId = ?", index, version)
        ids.append(version)
    db.commit()
    official_before = fetch_all(db, "SELECT VersionId, [Status] FROM [plan].ForecastVersion WHERE IsOfficial = 1 ORDER BY VersionId")

    set_setting(db, "Publish.KeepVisitorVersions", 1)
    try:
        result = run_cleanup(db)
    finally:
        set_setting(db, "Publish.KeepVisitorVersions", 20)
    states = dict(tuple(r) for r in fetch_all(db, "SELECT VersionId, [Status] FROM [plan].ForecastVersion WHERE VersionId IN (?, ?, ?)", *ids))
    assert states == {ids[0]: "Archived", ids[1]: "Archived", ids[2]: "Published"}, "the newest visitor version stays"
    assert result["versions_archived"] == 2
    assert [tuple(r) for r in fetch_all(db, "SELECT VersionId, [Status] FROM [plan].ForecastVersion WHERE IsOfficial = 1 ORDER BY VersionId")] == [
        tuple(r) for r in official_before], "official versions (and so the seed versions) are never archived"
    assert one(db, "SELECT COUNT(*) FROM rpt.Scenario WHERE ScenarioKey = ?", 1000 + ids[0]) == 0, "an archived version leaves rpt"


def test_db16_every_run_is_recorded_and_a_second_run_finds_nothing_more(db):
    first, second = run_cleanup(db), run_cleanup(db)
    assert second == {"hashes_removed": 0, "invoices_deleted": 0, "versions_archived": 0, "drafts_deleted": 0, "ai_usage_deleted": 0, "sessions_deleted": 0,
                      "rate_limits_deleted": 0}, (first, second)
    runs = fetch_all(db, "SELECT [Status], Message FROM app.JobRun WHERE JobName = 'nightly_cleanup' ORDER BY JobRunId")
    assert len(runs) >= 2 and all(r[0] == "Succeeded" for r in runs)
    assert "invoices deleted" in runs[-1][1]
    started = one(db, "SELECT MAX(StartedAtUtc) FROM app.JobRun WHERE JobName = 'nightly_cleanup'")
    assert abs((dt.datetime.now(dt.UTC).replace(tzinfo=None) - started).total_seconds()) < 3600
    json.dumps(second)  # the summary is plain data


def draft_with_children(connection, session_id, name):
    """A visitor draft the way Forecast Studio saves it: a version row with a driver set, an adjustment and an acknowledgement."""
    version = helpers.draft_version(connection, session_id, name)
    cursor = connection.cursor()
    cursor.execute("INSERT INTO [plan].DriverSet (VersionId, ScenarioId, ScenarioName, DriversJson) VALUES (?, N'base', N'Base', N'{}')", version)
    cursor.execute(
        "INSERT INTO [plan].Adjustment (VersionId, ScenarioId, AccountCode, MonthsJson, AdjType, Unit, Amount, Spread, Comment) "
        "VALUES (?, NULL, N'6040', N'[1]', N'decrease', N'pct', 5, N'perMonth', N'TEST cleanup')", version)
    cursor.execute("INSERT INTO [plan].Acknowledgement (VersionId, NoteId, NoteText, Comment) VALUES (?, N'n1', N'TEST note', N'TEST comment')", version)
    connection.commit()
    return version


def rows_of(connection, version):
    return [one(connection, f"SELECT COUNT(*) FROM [plan].{table} WHERE VersionId = ?", version)
            for table in ("ForecastVersion", "DriverSet", "Adjustment", "Acknowledgement")]


def test_4_1b_a_draft_of_a_session_gone_or_idle_for_30_days_is_deleted_with_its_rows_and_nothing_else_is(db):
    old, recent, vanished, owner = (helpers.new_session(db) for _ in range(4))
    db.cursor().execute("UPDATE app.Session SET LastSeenAtUtc = DATEADD(DAY, -45, SYSUTCDATETIME()) WHERE SessionId IN (?, ?)", old, owner)
    old_draft = draft_with_children(db, old, "TEST draft old session")
    recent_draft = draft_with_children(db, recent, "TEST draft recent session")
    vanished_draft = draft_with_children(db, vanished, "TEST draft vanished session")
    db.cursor().execute("DELETE FROM app.Session WHERE SessionId = ?", vanished)  # no foreign key: the draft stays behind without its session
    published = helpers.draft_version(db, owner, "TEST published of old session")
    helpers.publish(db, published, owner, helpers.payload_for(db, published))
    db.commit()
    seed_and_official = fetch_all(db, "SELECT VersionId, [Status] FROM [plan].ForecastVersion WHERE IsSeed = 1 OR IsOfficial = 1 ORDER BY VersionId")

    result = run_cleanup(db)

    assert result["drafts_deleted"] == 2
    assert rows_of(db, old_draft) == [0, 0, 0, 0], "the version and its driver set, adjustment and acknowledgement are all gone"
    assert rows_of(db, vanished_draft) == [0, 0, 0, 0]
    assert rows_of(db, recent_draft) == [1, 1, 1, 1], "a draft of a session seen recently stays"
    assert one(db, "SELECT [Status] FROM [plan].ForecastVersion WHERE VersionId = ?", published) == "Published", "a published version is never removed"
    assert fetch_all(db, "SELECT VersionId, [Status] FROM [plan].ForecastVersion WHERE IsSeed = 1 OR IsOfficial = 1 ORDER BY VersionId") == seed_and_official
    # a second run has nothing left to do
    assert run_cleanup(db)["drafts_deleted"] == 0


def test_4_1b_a_draft_that_is_the_parent_of_another_version_stays(db):
    old = helpers.new_session(db)
    db.cursor().execute("UPDATE app.Session SET LastSeenAtUtc = DATEADD(DAY, -45, SYSUTCDATETIME()) WHERE SessionId = ?", old)
    parent = draft_with_children(db, old, "TEST draft parent")
    child = helpers.draft_version(db, helpers.new_session(db), "TEST draft child")
    db.cursor().execute("UPDATE [plan].ForecastVersion SET ParentVersionId = ? WHERE VersionId = ?", parent, child)
    db.commit()
    assert run_cleanup(db)["drafts_deleted"] == 0
    assert rows_of(db, parent) == [1, 1, 1, 1]
    db.cursor().execute("UPDATE [plan].ForecastVersion SET ParentVersionId = NULL WHERE VersionId = ?", child)  # so the shared purge can delete both
    db.commit()


def test_4_1b_role_jobs_can_run_the_procedure_but_cannot_delete_versions_directly(db):
    with as_role_jobs(db):
        cursor = db.cursor()
        cursor.execute("EXEC [plan].usp_DeleteStaleDrafts @OlderThanDays = 30")
        assert cursor.fetchone()[0] == 0
        with pytest.raises(pyodbc.Error, match=r"\((229|262)\)"):
            cursor.execute("DELETE FROM [plan].ForecastVersion WHERE VersionId = -1")
        db.rollback()
        with pytest.raises(pyodbc.Error, match="50031"):
            cursor.execute("EXEC [plan].usp_DeleteStaleDrafts @OlderThanDays = 0")
        db.rollback()


def test_4_7_network_hashes_are_removed_after_a_day_and_recent_ones_stay(db):
    old, recent = helpers.new_session(db), helpers.new_session(db)
    db.cursor().execute("UPDATE app.Session SET CreatedAtUtc = DATEADD(HOUR, -24, SYSUTCDATETIME()) WHERE SessionId = ?", old)
    db.commit()
    result = run_cleanup(db)
    assert result["hashes_removed"] == 1
    assert one(db, "SELECT IpHash FROM app.Session WHERE SessionId = ?", old) is None, "the session stays, its hash does not"
    assert one(db, "SELECT IpHash FROM app.Session WHERE SessionId = ?", recent).rstrip() == "test"  # CHAR(64) pads
    db.cursor().execute("DELETE FROM app.Session WHERE SessionId = ?", old)  # the shared purge finds test sessions by their hash
    db.commit()


def test_4_7_visitor_versions_are_hidden_after_30_days_and_official_ones_never(db):
    ids = []
    for index, days in enumerate((31, 29)):
        session = helpers.new_session(db)
        version = helpers.draft_version(db, session, f"TEST cleanup age {index}")
        helpers.publish(db, version, session, helpers.payload_for(db, version))
        db.cursor().execute("UPDATE [plan].ForecastVersion SET PublishedAtUtc = DATEADD(DAY, ?, SYSUTCDATETIME()) WHERE VersionId = ?",
                            -days, version)
        ids.append(version)
    db.commit()
    old_official = "SELECT VersionId, [Status] FROM [plan].ForecastVersion WHERE IsOfficial = 1 ORDER BY VersionId"
    assert one(db, "SELECT COUNT(*) FROM [plan].ForecastVersion WHERE IsOfficial = 1 AND PublishedAtUtc < DATEADD(DAY, -30, SYSUTCDATETIME())") > 0
    official_before = [tuple(r) for r in fetch_all(db, old_official)]

    result = run_cleanup(db)

    assert result["versions_archived"] == 1
    states = dict(tuple(r) for r in fetch_all(db, "SELECT VersionId, [Status] FROM [plan].ForecastVersion WHERE VersionId IN (?, ?)", *ids))
    assert states == {ids[0]: "Archived", ids[1]: "Published"}
    assert [tuple(r) for r in fetch_all(db, old_official)] == official_before


def test_4_7_a_submitted_or_approved_version_of_an_idle_session_is_deleted_like_a_draft(db):
    old, recent = helpers.new_session(db), helpers.new_session(db)
    db.cursor().execute("UPDATE app.Session SET LastSeenAtUtc = DATEADD(DAY, -45, SYSUTCDATETIME()) WHERE SessionId = ?", old)
    versions = {}
    for status, session in (("Submitted", old), ("Approved", old), ("Submitted", recent)):
        version = draft_with_children(db, session, f"TEST {status} {len(versions)}")
        db.cursor().execute("UPDATE [plan].ForecastVersion SET [Status] = ? WHERE VersionId = ?", status, version)
        versions[version] = session
    db.commit()

    assert run_cleanup(db)["drafts_deleted"] == 2
    for version, session in versions.items():
        assert rows_of(db, version) == ([0, 0, 0, 0] if session == old else [1, 1, 1, 1])


def test_4_9_a_saved_draft_goes_with_the_idle_session_and_stays_while_it_is_in_use(db):
    old, recent = helpers.new_session(db), helpers.new_session(db)
    db.cursor().execute("UPDATE app.Session SET LastSeenAtUtc = DATEADD(DAY, -45, SYSUTCDATETIME()) WHERE SessionId = ?", old)
    kept = {}
    for session, name in ((old, "old"), (recent, "recent")):
        version = draft_with_children(db, session, f"TEST saved {name}")
        db.cursor().execute("UPDATE [plan].ForecastVersion SET SavedName = ?, SavedAtUtc = SYSUTCDATETIME() WHERE VersionId = ?", f"Saved {name}", version)
        kept[name] = version
    db.commit()

    assert run_cleanup(db)["drafts_deleted"] == 1
    assert rows_of(db, kept["old"]) == [0, 0, 0, 0]
    assert rows_of(db, kept["recent"]) == [1, 1, 1, 1]
