"""DB-12 (hardening, milestone 1.4 step 0a): the database itself refuses what the API must never do.

* ap.Invoice / ap.InvoiceLine: no INSERT of a non-draft invoice, no UPDATE or DELETE of a row whose invoice is not Draft,
  except from ap.usp_PostInvoice, ap.usp_ReverseInvoice and ap.usp_Cleanup (trigger + guard token, migration V011).
* role_invoices cannot update Status, Source, PostingDateKey or PostedAtUtc (column DENY).
* plan.ForecastVersion: role_forecast cannot update IsOfficial, IsSeed, PublishedAtUtc or PublishedBy; a version cannot
  become Published or Archived except through the procedures (trigger, migration V012).
Each blocked path must fail, and the procedures must still work.
"""

import datetime as dt

import helpers
import pytest
from conftest import fetch_all

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip these modules
pytestmark = pytest.mark.db

DENIED = r"\((229|230|262)\)"
INVOICE_GUARD = r"\(50141\)"
LINE_GUARD = r"\(50142\)"
VERSION_GUARD = r"\(50151\)"


def today_or_skip(conn):
    if not helpers.today_is_in_the_open_period(conn):
        pytest.skip("today is outside the open period of the demo Date table")


def posted_invoice(conn, session):
    """A posted EUR invoice of this session (posted through the procedure, as an app would)."""
    invoice = helpers.draft_invoice(conn, session)
    helpers.execute(conn, "EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = ?", invoice, session).fetchall()
    conn.commit()
    return invoice


def fails(cursor, conn, sql, pattern, *params):
    with pytest.raises(pyodbc.Error, match=pattern):
        cursor.execute(sql, *params)
    conn.rollback()


# ------------------------------------------------------------------------------------------ ap: triggers
def test_a_posted_invoice_cannot_be_updated_or_deleted_even_by_db_owner(scratch):
    today_or_skip(scratch)
    session = helpers.new_session(scratch)
    invoice = posted_invoice(scratch, session)
    cursor = scratch.cursor()
    fails(cursor, scratch, "UPDATE ap.Invoice SET ExtractionJson = N'{}' WHERE InvoiceId = ?", INVOICE_GUARD, invoice)
    fails(cursor, scratch, "UPDATE ap.Invoice SET [Status] = N'Draft' WHERE InvoiceId = ?", INVOICE_GUARD, invoice)
    fails(cursor, scratch, "DELETE FROM ap.Invoice WHERE InvoiceId = ?", INVOICE_GUARD + "|conflicted", invoice)
    assert fetch_all(scratch, "SELECT [Status] FROM ap.Invoice WHERE InvoiceId = ?", invoice)[0][0] == "Posted"


def test_the_lines_of_a_posted_invoice_cannot_be_added_changed_or_deleted(scratch):
    today_or_skip(scratch)
    invoice = posted_invoice(scratch, helpers.new_session(scratch))
    cursor = scratch.cursor()
    fails(cursor, scratch, "UPDATE ap.InvoiceLine SET NetAmount = 1 WHERE InvoiceId = ?", LINE_GUARD, invoice)
    fails(cursor, scratch, "DELETE FROM ap.InvoiceLine WHERE InvoiceId = ?", LINE_GUARD, invoice)
    fails(
        cursor, scratch,
        "INSERT INTO ap.InvoiceLine (InvoiceId, LineNumber, [Description], Quantity, UnitPriceLcy, NetAmount, TaxRate, AccountKey, DepartmentKey, RegionKey) "
        "SELECT ?, 9, 'TEST extra', 1, 1, 1, 0.19, a.AccountKey, a.DepartmentKey, 1 FROM demo.Account a WHERE a.AccountCode = '6240'",
        LINE_GUARD, invoice,
    )
    assert fetch_all(scratch, "SELECT COUNT(*), SUM(NetAmount) FROM ap.InvoiceLine WHERE InvoiceId = ?", invoice)[0][0] == 2


def test_a_new_invoice_cannot_be_inserted_as_posted(scratch):
    session = helpers.new_session(scratch)
    vendor = helpers.vendor(scratch)
    cursor = scratch.cursor()
    for status in ("Posted", "Reversed"):
        fails(
            cursor, scratch,
            "INSERT INTO ap.Invoice (InvoiceNumber, VendorId, InvoiceDate, PostingDateKey, Currency, NetAmountLcy, TaxAmountLcy, GrossAmountLcy, FxRate, "
            "GrossAmount, [Status], [Source], SessionId, PostedAtUtc) VALUES ('TEST-INS', ?, ?, 20261201, 'EUR', 100, 19, 119, 1, 119, ?, 'Upload', ?, SYSUTCDATETIME())",
            INVOICE_GUARD, vendor, helpers.as_of(scratch), status, session,
        )


def test_a_draft_invoice_and_its_lines_can_still_be_changed_and_deleted(scratch):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session)
    helpers.execute(scratch, "UPDATE ap.Invoice SET ExtractionJson = N'{}' WHERE InvoiceId = ?", invoice)
    helpers.execute(scratch, "UPDATE ap.InvoiceLine SET CodingChangedByUser = 1 WHERE InvoiceId = ? AND LineNumber = 1", invoice)
    helpers.execute(scratch, "DELETE FROM ap.InvoiceLine WHERE InvoiceId = ? AND LineNumber = 2", invoice)
    scratch.commit()
    assert fetch_all(scratch, "SELECT COUNT(*) FROM ap.InvoiceLine WHERE InvoiceId = ?", invoice)[0][0] == 1
    helpers.execute(scratch, "DELETE FROM ap.InvoiceLine WHERE InvoiceId = ?", invoice)
    helpers.execute(scratch, "DELETE FROM ap.Invoice WHERE InvoiceId = ?", invoice)
    scratch.commit()
    assert fetch_all(scratch, "SELECT COUNT(*) FROM ap.Invoice WHERE InvoiceId = ?", invoice)[0][0] == 0


# ------------------------------------------------------------------------------------------ ap: roles and procedures
@pytest.mark.parametrize("column, value", [("[Status]", "N'Posted'"), ("[Source]", "N'Seed'"), ("PostingDateKey", "20261201"),
                                           ("PostedAtUtc", "SYSUTCDATETIME()")])
def test_role_invoices_cannot_update_the_protected_columns_even_of_its_own_draft(scratch, role_user, column, value):
    invoice = helpers.draft_invoice(scratch, helpers.new_session(scratch))
    with role_user("role_invoices") as cursor:
        fails(cursor, scratch, f"UPDATE ap.Invoice SET {column} = {value} WHERE InvoiceId = ?", DENIED, invoice)
    assert fetch_all(scratch, "SELECT [Status] FROM ap.Invoice WHERE InvoiceId = ?", invoice)[0][0] == "Draft"


def test_role_invoices_can_still_edit_its_draft_but_not_a_posted_invoice(scratch, role_user):
    today_or_skip(scratch)
    session = helpers.new_session(scratch)
    draft = helpers.draft_invoice(scratch, session)
    posted = posted_invoice(scratch, helpers.new_session(scratch))
    with role_user("role_invoices") as cursor:
        cursor.execute("UPDATE ap.Invoice SET ExtractionJson = N'{}' WHERE InvoiceId = ?", draft)
        cursor.execute("UPDATE ap.InvoiceLine SET CodingChangedByUser = 1 WHERE InvoiceId = ? AND LineNumber = 1", draft)
        scratch.commit()
        fails(cursor, scratch, "UPDATE ap.Invoice SET ExtractionJson = N'{}' WHERE InvoiceId = ?", INVOICE_GUARD, posted)
        fails(cursor, scratch, "UPDATE ap.InvoiceLine SET CodingChangedByUser = 1 WHERE InvoiceId = ?", LINE_GUARD, posted)


def test_role_invoices_can_post_and_reverse_through_the_procedures_and_the_guard_closes_afterwards(scratch, role_user):
    today_or_skip(scratch)
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session)
    with role_user("role_invoices") as cursor:
        cursor.execute("EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = ?", invoice, session)
        cursor.fetchall()
        scratch.commit()
        cursor.execute("EXEC [ap].usp_ReverseInvoice @InvoiceId = ?, @SessionId = ?, @Reason = N'TEST duplicate'", invoice, session)
        cursor.fetchall()
        scratch.commit()
        # in the same session, right after the procedure: the guard is closed again
        cursor.execute("SELECT SESSION_CONTEXT(N'ap_guard')")
        assert not cursor.fetchone()[0]
        fails(cursor, scratch, "UPDATE ap.Invoice SET ExtractionJson = N'{}' WHERE InvoiceId = ?", INVOICE_GUARD, invoice)
    assert fetch_all(scratch, "SELECT [Status] FROM ap.Invoice WHERE InvoiceId = ?", invoice)[0][0] == "Reversed"


def test_an_app_cannot_fake_the_guard_by_setting_session_context_itself(scratch, role_user):
    today_or_skip(scratch)
    posted = posted_invoice(scratch, helpers.new_session(scratch))
    with role_user("role_invoices") as cursor:
        cursor.execute("EXEC sys.sp_set_session_context @key = N'ap_guard', @value = N'00000000-0000-0000-0000-000000000000'")
        fails(cursor, scratch, "UPDATE ap.Invoice SET ExtractionJson = N'{}' WHERE InvoiceId = ?", INVOICE_GUARD, posted)
        for attempt in ("SELECT * FROM ap.ProcGuard", "INSERT INTO ap.ProcGuard (SessionId, Token) VALUES (@@SPID, NEWID())",
                        "EXEC ap.usp_GuardOpen"):
            fails(cursor, scratch, attempt, r"\((229|230|262)\)")


def test_a_failed_procedure_leaves_no_guard_behind(scratch):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session)
    with pytest.raises(pyodbc.Error, match=r"\(50112\)"):  # only a posted invoice can be reversed
        helpers.execute(scratch, "EXEC [ap].usp_ReverseInvoice @InvoiceId = ?, @SessionId = ?, @Reason = N'x'", invoice, session)
    scratch.rollback()
    assert fetch_all(scratch, "SELECT COUNT(*) FROM ap.ProcGuard WHERE SessionId = @@SPID")[0][0] == 0


def test_cleanup_still_deletes_old_posted_visitor_invoices_but_not_seed_rows(scratch, role_user):
    today_or_skip(scratch)
    session = helpers.new_session(scratch)
    old = posted_invoice(scratch, session)
    helpers.execute(scratch, "ALTER TABLE ap.Invoice DISABLE TRIGGER ALL")
    helpers.execute(scratch, "UPDATE ap.Invoice SET CreatedAtUtc = DATEADD(DAY, -40, SYSUTCDATETIME()) WHERE InvoiceId = ?", old)
    helpers.execute(scratch, "ALTER TABLE ap.Invoice ENABLE TRIGGER ALL")
    scratch.commit()
    seed_before = fetch_all(scratch, "SELECT COUNT(*) FROM ap.Invoice WHERE [Source] = 'Seed'")[0][0]
    with role_user("role_jobs") as cursor:
        cursor.execute("EXEC [ap].usp_Cleanup")
        assert cursor.fetchone()[0] >= 1
        scratch.commit()
    assert fetch_all(scratch, "SELECT COUNT(*) FROM ap.Invoice WHERE InvoiceId = ?", old)[0][0] == 0
    assert fetch_all(scratch, "SELECT COUNT(*) FROM ap.Invoice WHERE [Source] = 'Seed'")[0][0] == seed_before


# ------------------------------------------------------------------------------------------ plan
@pytest.mark.parametrize("assignment", ["IsOfficial = 1", "IsSeed = 1", "PublishedAtUtc = SYSUTCDATETIME()", "PublishedBy = N'me'"])
def test_role_forecast_cannot_update_the_publish_columns(scratch, role_user, assignment):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST guard cols")
    with role_user("role_forecast") as cursor:
        fails(cursor, scratch, f"UPDATE [plan].ForecastVersion SET {assignment} WHERE VersionId = ?", DENIED, version)


def test_role_forecast_can_still_move_its_draft_through_submit_and_approve(scratch, role_user):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST guard flow")
    with role_user("role_forecast") as cursor:
        for status in ("Submitted", "Approved"):
            cursor.execute("UPDATE [plan].ForecastVersion SET [Status] = ?, Comment = N'ok', UpdatedAtUtc = SYSUTCDATETIME() WHERE VersionId = ?",
                           status, version)
            scratch.commit()
    assert fetch_all(scratch, "SELECT [Status] FROM [plan].ForecastVersion WHERE VersionId = ?", version)[0][0] == "Approved"


def test_a_version_cannot_be_published_or_archived_by_a_plain_update(scratch, role_user):
    session = helpers.new_session(scratch)
    draft = helpers.draft_version(scratch, session, "TEST guard draft")
    published = helpers.draft_version(scratch, session, "TEST guard published")
    helpers.publish(scratch, published, session, helpers.payload_for(scratch, published))
    with role_user("role_forecast") as cursor:
        fails(cursor, scratch, "UPDATE [plan].ForecastVersion SET [Status] = N'Published' WHERE VersionId = ?", VERSION_GUARD, draft)
        fails(cursor, scratch, "UPDATE [plan].ForecastVersion SET [Status] = N'Archived' WHERE VersionId = ?", VERSION_GUARD, published)
        fails(cursor, scratch, "UPDATE [plan].ForecastVersion SET [Status] = N'Draft' WHERE VersionId = ?", VERSION_GUARD, published)
    # the same rules hold for db_owner: the trigger checks the data, not the caller
    fails(scratch.cursor(), scratch, "UPDATE [plan].ForecastVersion SET [Status] = N'Published' WHERE VersionId = ?", VERSION_GUARD, draft)
    assert fetch_all(scratch, "SELECT [Status] FROM [plan].ForecastVersion WHERE VersionId = ?", published)[0][0] == "Published"


def test_role_forecast_cannot_insert_an_official_seed_published_or_archived_version(scratch, role_user):
    free_month = helpers.free_official_month(scratch)  # so the guard answers, not the one-official-per-month index (V019)
    with role_user("role_forecast") as cursor:
        for columns in ("IsOfficial, SessionId", "IsSeed, SessionId"):
            fails(
                cursor, scratch,
                f"INSERT INTO [plan].ForecastVersion (VersionName, AsOfDate, [Status], ForecastCase, {columns}) "
                f"VALUES (N'TEST guard ins', ?, N'Draft', N'Base', 1, {'NULL' if 'IsOfficial' in columns else 'NEWID()'})",
                VERSION_GUARD, free_month,
            )
        for status in ("Published", "Archived"):
            fails(
                cursor, scratch,
                "INSERT INTO [plan].ForecastVersion (VersionName, AsOfDate, [Status], ForecastCase, SessionId) "
                f"VALUES (N'TEST guard ins', ?, N'{status}', N'Base', NEWID())",
                VERSION_GUARD, dt.date(2026, 9, 30),
            )


def test_publish_and_archive_procedures_still_work_for_role_forecast_and_role_jobs(scratch, role_user):
    import json

    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST guard proc")
    official = helpers.draft_version(scratch, None, "TEST guard official", official=True)
    with role_user("role_forecast") as cursor:
        cursor.execute("EXEC [plan].usp_PublishVersion @VersionId = ?, @SessionId = ?, @PayloadJson = ?, @PublishedBy = 'T'",
                       version, session, json.dumps(helpers.payload_for(scratch, version)))
        cursor.fetchall()
        scratch.commit()
        cursor.execute("EXEC [plan].usp_ArchiveVersion @VersionId = ?, @SessionId = ?", version, session)
        scratch.commit()
    with role_user("role_jobs") as cursor:
        cursor.execute("EXEC [plan].usp_PublishVersion @VersionId = ?, @SessionId = NULL, @PayloadJson = ?, @PublishedBy = 'Job'",
                       official, json.dumps(helpers.payload_for(scratch, official)))
        cursor.fetchall()
        scratch.commit()
    statuses = dict(fetch_all(scratch, "SELECT VersionId, [Status] FROM [plan].ForecastVersion WHERE VersionId IN (?, ?)", version, official))
    assert statuses == {version: "Archived", official: "Published"}
