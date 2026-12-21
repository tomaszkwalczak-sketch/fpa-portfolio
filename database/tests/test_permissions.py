"""DB-12: the permissions matrix of docs/DATA_CONTRACT.md section 4, tested with temporary users WITHOUT LOGIN.

The users are created by the fixture (never by a migration) and exist only during a test. Each role must be able to do
exactly what the contract lists (plus the three additions recorded in the contract change log) and nothing more.
"""

import datetime as dt

import helpers
import pytest
from conftest import fetch_all

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip these modules
pytestmark = pytest.mark.db

SEL, INS, UPD, DEL, EXE = "SELECT", "INSERT", "UPDATE", "DELETE", "EXECUTE"
SIU, SIUD = {SEL, INS, UPD}, {SEL, INS, UPD, DEL}
SESSION_TABLES = {"app.Session": SIU, "app.AiUsage": SIU, "app.RateLimit": SIU}

# schema-level grants: role -> schema -> permissions on every object in that schema
SCHEMA_GRANTS = {
    "role_reader": {"rpt": {SEL}},
    "role_forecast": {"demo": {SEL}, "rpt": {SEL}},
    "role_invoices": {},
    "role_platform": {},
    "role_jobs": {"demo": SIUD, "rpt": {SEL}},
}
# object-level grants: role -> object -> permissions
OBJECT_GRANTS = {
    "role_reader": {},
    "role_forecast": {
        # V012: UPDATE on plan.ForecastVersion is limited by column (IsOfficial, IsSeed, PublishedAtUtc, PublishedBy are denied), so
        # the table-level UPDATE right is gone; test_guards.py checks the columns one by one.
        "plan.ForecastVersion": {SEL, INS}, "plan.DriverSet": SIU, "plan.Adjustment": SIUD, "plan.Acknowledgement": {SEL, INS, DEL},
        "plan.ModelRun": {SEL}, "plan.Setting": {SEL}, "plan.vw_AllocationMix": {SEL},
        "plan.usp_PublishVersion": {EXE}, "plan.usp_ArchiveVersion": {EXE}, "plan.usp_DeleteSavedDraft": {EXE}, **SESSION_TABLES,
    },
    "role_invoices": {
        **{f"demo.{t}": {SEL} for t in ("Date", "Department", "Account", "Region", "Product", "CustomerSegment", "ProfitAndLossLine", "FxRate")},
        "ap.Vendor": {SEL}, "ap.BalanceSheetAccount": {SEL}, "ap.usp_EnsureVendor": {EXE},  # V022
        # V011: UPDATE on ap.Invoice is limited by column (Status, Source, PostingDateKey, PostedAtUtc are denied); see test_guards.py
        "ap.Invoice": {SEL, INS}, "ap.InvoiceLine": SIU,
        "ap.usp_PostInvoice": {EXE}, "ap.usp_ReverseInvoice": {EXE}, **SESSION_TABLES,
    },
    "role_platform": {"rpt.OpenInvoices": {SEL}, "rpt.ApVendor": {SEL}, **SESSION_TABLES},
    "role_jobs": {
        "plan.ForecastVersion": SIU, "plan.DriverSet": SIUD, "plan.ModelRun": SIUD, "plan.Setting": {SEL, UPD},
        "plan.usp_PublishVersion": {EXE}, "plan.usp_ArchiveVersion": {EXE}, "plan.usp_DeleteStaleDrafts": {EXE}, "ap.usp_Cleanup": {EXE},
        "ap.usp_PostInvoice": {EXE}, "ap.usp_ReverseInvoice": {EXE},
        "app.JobRun": SIUD, "app.Session": {SEL, DEL}, "app.AiUsage": {SEL, DEL}, "app.RateLimit": {SEL, DEL},
    },
}
ROLES = list(SCHEMA_GRANTS)
SCHEMAS = ("dbo", "demo", "plan", "ap", "app", "rpt")
DATABASE_RIGHTS = ("CREATE TABLE", "CREATE VIEW", "CREATE PROCEDURE", "CREATE FUNCTION", "CREATE SCHEMA", "ALTER ANY SCHEMA",
                   "ALTER ANY USER", "ALTER ANY ROLE", "CONTROL", "ALTER")
DENIED = r"\((229|262|3701|4902|1088|15151|2760|916)\)"


def expected_permissions(role, schema, name, kind):
    granted = set(SCHEMA_GRANTS[role].get(schema, set())) | set(OBJECT_GRANTS[role].get(f"{schema}.{name}", set()))
    relevant = {EXE} if kind == "P" else ({SEL} if kind == "IF" else {SEL, INS, UPD, DEL})
    return granted & relevant


def all_objects(conn):
    return [(s, n, t.strip()) for s, n, t in fetch_all(
        conn,
        "SELECT s.name, o.name, o.type FROM sys.objects o JOIN sys.schemas s ON s.schema_id = o.schema_id "
        "WHERE s.name IN ('dbo','demo','plan','ap','app','rpt') AND o.type IN ('U','V','P','IF') AND o.is_ms_shipped = 0 "
        "ORDER BY s.name, o.name")]


# ---------------------------------------------------------------- the matrix: exactly what the contract lists
@pytest.mark.readonly
@pytest.mark.parametrize("role", ROLES)
def test_each_role_can_do_exactly_what_the_contract_lists(conn, role_user, role):
    objects = all_objects(conn)
    assert len(objects) > 60
    with role_user(role) as cursor:
        actual = {}
        for schema, name, kind in objects:
            perms = [EXE] if kind == "P" else ([SEL] if kind == "IF" else [SEL, INS, UPD, DEL])
            granted = set()
            for perm in perms:
                cursor.execute("SELECT HAS_PERMS_BY_NAME(?, 'OBJECT', ?)", f"[{schema}].[{name}]", perm)
                if cursor.fetchone()[0] == 1:
                    granted.add(perm)
            actual[f"{schema}.{name}"] = granted
    expected = {f"{s}.{n}": expected_permissions(role, s, n, k) for s, n, k in objects}
    differences = {key: (sorted(actual[key]), sorted(expected[key])) for key in expected if actual[key] != expected[key]}
    assert differences == {}, f"{role}: (actual, expected) differs"


@pytest.mark.readonly
@pytest.mark.parametrize("role", ROLES)
def test_no_role_can_alter_create_or_drop_or_touch_dbo(conn, role_user, role):
    with role_user(role) as cursor:
        for right in DATABASE_RIGHTS:
            cursor.execute("SELECT HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE', ?)", right)
            assert cursor.fetchone()[0] == 0, f"{role} has {right} on the database"
        for schema in SCHEMAS:
            cursor.execute("SELECT HAS_PERMS_BY_NAME(?, 'SCHEMA', 'ALTER')", schema)
            assert cursor.fetchone()[0] == 0, f"{role} can alter schema {schema}"
        for attempt in ("CREATE TABLE dbo.t_denied (a INT)", "ALTER TABLE demo.Region ADD x INT", "DROP TABLE demo.Region",
                        "SELECT TOP 1 * FROM dbo.SchemaVersion"):
            with pytest.raises(pyodbc.Error, match=DENIED):
                cursor.execute(attempt)
            conn.rollback()


# ---------------------------------------------------------------- behaviour that matters
def test_role_reader_reads_rpt_but_not_demo_or_plan(conn, role_user):
    with role_user("role_reader") as cursor:
        cursor.execute("SELECT COUNT(*) FROM rpt.Financials")
        assert cursor.fetchone()[0] > 0
        for table in ("demo.Date", "demo.Financials", "[plan].Setting", "[plan].ForecastVersion", "ap.Invoice"):
            with pytest.raises(pyodbc.Error, match=DENIED):
                cursor.execute(f"SELECT TOP 1 * FROM {table}")
            conn.rollback()


def test_role_forecast_cannot_write_published_or_journal_tables_directly(conn, role_user):
    with role_user("role_forecast") as cursor:
        for attempt in ("SELECT TOP 1 * FROM [plan].PublishedFinancials", "DELETE FROM [plan].PublishedFinancials",
                        "INSERT INTO ap.JournalEntry (InvoiceId, PostingDateKey, EntryType) VALUES (1, 20261101, 'Post')",
                        "EXEC [ap].usp_PostInvoice @InvoiceId = 1, @SessionId = NULL"):
            with pytest.raises(pyodbc.Error, match=DENIED):
                cursor.execute(attempt)
            conn.rollback()


def test_role_invoices_cannot_write_the_journal_or_run_cleanup(conn, role_user):
    with role_user("role_invoices") as cursor:
        for attempt in ("INSERT INTO ap.JournalEntry (InvoiceId, PostingDateKey, EntryType) VALUES (1, 20261101, 'Post')",
                        "DELETE FROM ap.JournalLine", "EXEC [ap].usp_Cleanup", "SELECT TOP 1 * FROM demo.Financials",
                        "SELECT TOP 1 * FROM [plan].Setting"):
            with pytest.raises(pyodbc.Error, match=DENIED):
                cursor.execute(attempt)
            conn.rollback()


def test_role_platform_reads_only_open_invoices_and_vendors(conn, role_user):
    with role_user("role_platform") as cursor:
        cursor.execute("SELECT COUNT(*) FROM rpt.OpenInvoices")
        assert cursor.fetchone()[0] > 0
        cursor.execute("SELECT COUNT(*) FROM rpt.ApVendor")
        assert cursor.fetchone()[0] == 12
        for table in ("rpt.Financials", "rpt.ApInvoice", "ap.Invoice", "demo.Date"):
            with pytest.raises(pyodbc.Error, match=DENIED):
                cursor.execute(f"SELECT TOP 1 * FROM {table}")
            conn.rollback()


# ---------------------------------------------------------------- the posting-date rule, with real roles
def test_an_app_role_cannot_choose_a_posting_date_even_for_a_seed_invoice(scratch, role_user):
    session = helpers.new_session(scratch)
    seed_invoice = helpers.draft_invoice(scratch, session, source="Seed")
    day = helpers.as_of(scratch) + dt.timedelta(days=15)
    with role_user("role_invoices") as cursor:
        with pytest.raises(pyodbc.Error, match=r"\(50103\)"):
            cursor.execute("EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = ?, @PostingDate = ?", seed_invoice, session, day)
        scratch.rollback()
    status = fetch_all(scratch, "SELECT [Status] FROM ap.Invoice WHERE InvoiceId = ?", seed_invoice)[0][0]
    assert status == "Draft"


def test_role_jobs_may_post_a_seed_invoice_on_a_chosen_date(scratch, role_user):
    session = helpers.new_session(scratch)
    seed_invoice = helpers.draft_invoice(scratch, session, source="Seed")
    day = helpers.as_of(scratch) + dt.timedelta(days=15)
    with role_user("role_jobs") as cursor:
        cursor.execute("EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = NULL, @PostingDate = ?", seed_invoice, day)
        cursor.fetchall()
        scratch.commit()
    row = fetch_all(scratch, "SELECT [Status], PostingDateKey FROM ap.Invoice WHERE InvoiceId = ?", seed_invoice)[0]
    assert tuple(row) == ("Posted", day.year * 10000 + day.month * 100 + day.day)


def test_role_invoices_posts_its_own_draft_today_but_not_another_sessions(scratch, role_user):
    if not helpers.today_is_in_the_open_period(scratch):
        pytest.skip("today is outside the open period of the demo Date table")
    mine, other = helpers.new_session(scratch), helpers.new_session(scratch)
    own_invoice = helpers.draft_invoice(scratch, mine)
    foreign_invoice = helpers.draft_invoice(scratch, other)
    with role_user("role_invoices") as cursor:
        with pytest.raises(pyodbc.Error, match=r"\(50104\)"):
            cursor.execute("EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = ?", foreign_invoice, mine)
        scratch.rollback()
        cursor.execute("EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = ?", own_invoice, mine)
        cursor.fetchall()
        scratch.commit()
    assert fetch_all(scratch, "SELECT [Status] FROM ap.Invoice WHERE InvoiceId = ?", own_invoice)[0][0] == "Posted"


# ---------------------------------------------------------------- versions with real roles
def test_a_visitor_role_cannot_archive_another_visitors_version_or_publish_an_official_one(scratch, role_user):
    owner, other = helpers.new_session(scratch), helpers.new_session(scratch)
    version = helpers.draft_version(scratch, owner, "TEST role archive")
    helpers.publish(scratch, version, owner, helpers.payload_for(scratch, version))
    official = helpers.draft_version(scratch, None, "TEST role official", official=True)
    with role_user("role_forecast") as cursor:
        with pytest.raises(pyodbc.Error, match=r"\(50023\)"):  # another session's version
            cursor.execute("EXEC [plan].usp_ArchiveVersion @VersionId = ?, @SessionId = ?", version, other)
        scratch.rollback()
        with pytest.raises(pyodbc.Error, match=r"\(50003\)"):  # official versions are published by jobs only
            cursor.execute("EXEC [plan].usp_PublishVersion @VersionId = ?, @SessionId = ?, @PayloadJson = ?, @PublishedBy = 'T'",
                           official, owner, "{}")
        scratch.rollback()
        cursor.execute("EXEC [plan].usp_ArchiveVersion @VersionId = ?, @SessionId = ?", version, owner)  # its own: allowed
        scratch.commit()
    assert fetch_all(scratch, "SELECT [Status] FROM [plan].ForecastVersion WHERE VersionId = ?", version)[0][0] == "Archived"


def test_role_jobs_can_publish_an_official_version(scratch, role_user):
    official = helpers.draft_version(scratch, None, "TEST jobs official", official=True)
    payload = helpers.payload_for(scratch, official)
    import json

    with role_user("role_jobs") as cursor:
        cursor.execute("EXEC [plan].usp_PublishVersion @VersionId = ?, @SessionId = NULL, @PayloadJson = ?, @PublishedBy = 'Job'",
                       official, json.dumps(payload))
        cursor.fetchall()
        scratch.commit()
    assert fetch_all(scratch, "SELECT [Status], IsOfficial FROM [plan].ForecastVersion WHERE VersionId = ?", official)[0][0] == "Published"
