"""DB-13: ap.usp_PostInvoice, ap.usp_ReverseInvoice and ap.usp_Cleanup (success and failure paths)."""

import datetime as dt
from decimal import Decimal

import helpers
import pytest
from conftest import fetch_all

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip these modules
pytestmark = pytest.mark.db


@pytest.fixture
def today(scratch):
    if not helpers.today_is_in_the_open_period(scratch):
        pytest.skip("today is outside the open period of the demo Date table")
    return dt.datetime.now(dt.UTC).date()


def post(conn, invoice_id, session, posting_date=None):
    cursor = helpers.execute(conn, "EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = ?, @PostingDate = ?", invoice_id, session, posting_date)
    entry = cursor.fetchone()[0]
    conn.commit()
    return entry


def reverse(conn, invoice_id, session, reason="Duplicate", posting_date=None):
    cursor = helpers.execute(
        conn, "EXEC [ap].usp_ReverseInvoice @InvoiceId = ?, @SessionId = ?, @Reason = ?, @PostingDate = ?", invoice_id, session, reason, posting_date
    )
    entry = cursor.fetchone()[0]
    conn.commit()
    return entry


def invoice_status(conn, invoice_id):
    return fetch_all(conn, "SELECT [Status] FROM ap.Invoice WHERE InvoiceId = ?", invoice_id)[0][0]


def entry_lines(conn, entry):
    return [tuple(r) for r in fetch_all(conn, "SELECT LedgerAccountCode, Debit, Credit FROM ap.JournalLine WHERE JournalEntryId = ? ORDER BY LineNumber", entry)]


def entries_for(conn, invoice_id):
    return fetch_all(conn, "SELECT COUNT(*) FROM ap.JournalEntry WHERE InvoiceId = ?", invoice_id)[0][0]


# ---------------------------------------------------------------- posting
def test_post_creates_a_balanced_entry_with_pnl_vat_and_payable_lines(scratch, today):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session)
    entry = post(scratch, invoice, session)

    lines = entry_lines(scratch, entry)
    assert lines == [
        ("6240", Decimal("1000.00"), Decimal("0.00")),
        ("6220", Decimal("500.00"), Decimal("0.00")),
        ("1420", Decimal("285.00"), Decimal("0.00")),
        ("2010", Decimal("0.00"), Decimal("1785.00")),
    ]
    assert sum(d for _, d, _ in lines) == sum(c for _, _, c in lines)
    assert invoice_status(scratch, invoice) == "Posted"
    posting_key = fetch_all(scratch, "SELECT PostingDateKey FROM ap.Invoice WHERE InvoiceId = ?", invoice)[0][0]
    assert posting_key == today.year * 10000 + today.month * 100 + today.day, "posts today"
    assert posting_key > helpers.as_of_key(scratch), "inside the open period"
    assert fetch_all(scratch, "SELECT COUNT(*) FROM rpt.ApJournalLine WHERE InvoiceKey = ?", invoice)[0][0] == 4


def test_posting_a_non_draft_invoice_fails(scratch, today):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session)
    post(scratch, invoice, session)
    with pytest.raises(pyodbc.Error, match=r"\(50102\)"):
        post(scratch, invoice, session)
    scratch.rollback()
    assert entries_for(scratch, invoice) == 1


def test_another_session_cannot_post_the_invoice(scratch, today):
    owner, other = helpers.new_session(scratch), helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, owner)
    with pytest.raises(pyodbc.Error, match=r"\(50104\)"):
        post(scratch, invoice, other)
    scratch.rollback()
    assert invoice_status(scratch, invoice) == "Draft"


def test_an_unbalanced_invoice_is_rejected_and_leaves_nothing_behind(scratch, today):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session, unbalanced=True)  # lines + tax are EUR 5.00 above the gross amount
    with pytest.raises(pyodbc.Error, match=r"\(50108\)"):
        post(scratch, invoice, session)
    scratch.rollback()
    assert invoice_status(scratch, invoice) == "Draft"
    assert entries_for(scratch, invoice) == 0


def test_an_invoice_without_lines_is_rejected(scratch, today):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session)
    helpers.execute(scratch, "DELETE FROM ap.InvoiceLine WHERE InvoiceId = ?", invoice)
    scratch.commit()
    with pytest.raises(pyodbc.Error, match=r"\(50107\)"):
        post(scratch, invoice, session)
    scratch.rollback()


# ---------------------------------------------------------------- the posting date rules
def test_a_posting_date_is_rejected_for_an_invoice_that_is_not_seed(scratch, today):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session, source="Upload")
    with pytest.raises(pyodbc.Error, match=r"\(50103\)"):  # even the owner (db_owner) may not choose a date for a visitor invoice
        post(scratch, invoice, session, posting_date=dt.date.fromisoformat(f"{today:%Y-%m-%d}"))
    scratch.rollback()
    assert invoice_status(scratch, invoice) == "Draft"


def test_a_seed_invoice_can_be_posted_on_a_chosen_date_by_the_owner(scratch):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session, source="Seed")
    day = helpers.as_of(scratch) + dt.timedelta(days=10)
    post(scratch, invoice, None, posting_date=day)
    key = fetch_all(scratch, "SELECT PostingDateKey FROM ap.Invoice WHERE InvoiceId = ?", invoice)[0][0]
    assert key == day.year * 10000 + day.month * 100 + day.day


def test_the_posting_date_must_be_inside_the_open_period(scratch):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session, source="Seed")
    with pytest.raises(pyodbc.Error, match=r"\(50105\)"):
        post(scratch, invoice, None, posting_date=helpers.as_of(scratch))  # the as-of month-end itself is closed
    scratch.rollback()
    assert invoice_status(scratch, invoice) == "Draft"


# ---------------------------------------------------------------- reversal
def test_reversal_creates_the_mirror_entry_and_sets_the_status(scratch, today):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session)
    original = post(scratch, invoice, session)
    mirror = reverse(scratch, invoice, session, "Duplicate invoice")

    original_lines, mirror_lines = entry_lines(scratch, original), entry_lines(scratch, mirror)
    assert [(code, credit, debit) for code, debit, credit in original_lines] == mirror_lines
    assert sum(d for _, d, _ in mirror_lines) == sum(c for _, _, c in mirror_lines)
    assert invoice_status(scratch, invoice) == "Reversed"
    types = [r[0] for r in fetch_all(scratch, "SELECT EntryType FROM ap.JournalEntry WHERE InvoiceId = ? ORDER BY JournalEntryId", invoice)]
    assert types == ["Post", "Reversal"]


def test_reversal_failure_paths(scratch, today):
    session = helpers.new_session(scratch)
    draft = helpers.draft_invoice(scratch, session)
    with pytest.raises(pyodbc.Error, match=r"\(50112\)"):  # a draft cannot be reversed
        reverse(scratch, draft, session)
    scratch.rollback()
    posted = helpers.draft_invoice(scratch, session)
    post(scratch, posted, session)
    with pytest.raises(pyodbc.Error, match=r"\(50113\)"):  # a reason is required
        reverse(scratch, posted, session, reason="  ")
    scratch.rollback()
    reverse(scratch, posted, session)
    with pytest.raises(pyodbc.Error, match=r"\(50112\)"):  # cannot be reversed twice
        reverse(scratch, posted, session)
    scratch.rollback()
    assert entries_for(scratch, posted) == 2


def test_a_reversal_cannot_be_dated_before_the_original_posting(scratch):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session, source="Seed")
    day = helpers.as_of(scratch) + dt.timedelta(days=20)
    post(scratch, invoice, None, posting_date=day)
    with pytest.raises(pyodbc.Error, match=r"\(50114\)"):
        reverse(scratch, invoice, None, posting_date=day - dt.timedelta(days=1))
    scratch.rollback()
    assert invoice_status(scratch, invoice) == "Posted"


# ---------------------------------------------------------------- cleanup
def seed_invoice_count(conn):
    return fetch_all(conn, "SELECT COUNT(*) FROM ap.Invoice WHERE [Source] = 'Seed' AND InvoiceNumber NOT LIKE 'TEST-%'")[0][0]


def test_cleanup_deletes_old_visitor_invoices_and_never_seed_rows(scratch):
    session = helpers.new_session(scratch)
    old, fresh = helpers.draft_invoice(scratch, session), helpers.draft_invoice(scratch, session)
    seed_old = helpers.draft_invoice(scratch, session, source="Seed")
    helpers.execute(scratch, "UPDATE ap.Invoice SET CreatedAtUtc = DATEADD(DAY, -40, SYSUTCDATETIME()) WHERE InvoiceId IN (?, ?)", old, seed_old)
    scratch.commit()
    before = seed_invoice_count(scratch)
    assert before >= 40

    deleted = helpers.execute(scratch, "EXEC [ap].usp_Cleanup").fetchone()[0]
    scratch.commit()
    assert deleted == 1
    exists = {i: fetch_all(scratch, "SELECT COUNT(*) FROM ap.Invoice WHERE InvoiceId = ?", i)[0][0] for i in (old, fresh, seed_old)}
    assert exists == {old: 0, fresh: 1, seed_old: 1}, "the old visitor invoice goes; the fresh one and the seed one stay"
    assert seed_invoice_count(scratch) == before


def test_cleanup_keeps_only_the_newest_visitor_invoices_beyond_the_cap(scratch):
    helpers.execute(scratch, "UPDATE [plan].Setting SET SettingValue = '1' WHERE SettingKey = 'Ap.Cleanup.KeepNewest'")
    scratch.commit()
    try:
        session = helpers.new_session(scratch)
        ids = [helpers.draft_invoice(scratch, session) for _ in range(3)]
        helpers.execute(scratch, "EXEC [ap].usp_Cleanup").fetchone()
        scratch.commit()
        left = [r[0] for r in fetch_all(scratch, "SELECT InvoiceId FROM ap.Invoice WHERE InvoiceId IN (?, ?, ?)", *ids)]
        assert left == [max(ids)]
    finally:
        helpers.execute(scratch, "UPDATE [plan].Setting SET SettingValue = '300' WHERE SettingKey = 'Ap.Cleanup.KeepNewest'")
        scratch.commit()


# ---------------------------------------------------------------- exchange rates (contract section 2)
def test_foreign_currency_is_divided_by_the_rate_never_multiplied(scratch, today):
    """FxRate = units of the foreign currency per 1 EUR, so EUR = Lcy / FxRate: 1190 USD at 1.25 is 952.00 EUR."""
    session = helpers.new_session(scratch)
    vendor_id = helpers.vendor(scratch, "USD")
    invoice = helpers.execute_returning(
        scratch,
        "INSERT INTO ap.Invoice (InvoiceNumber, VendorId, InvoiceDate, Currency, NetAmountLcy, TaxAmountLcy, GrossAmountLcy, FxRate, "
        "GrossAmount, [Status], [Source], SessionId) OUTPUT INSERTED.InvoiceId VALUES ('TEST-FX-1', ?, ?, 'USD', 1000, 190, 1190, 1.25, "
        "952.00, 'Draft', 'Upload', ?)", vendor_id, helpers.as_of(scratch), session,
    ).fetchone()[0]
    helpers.execute(
        scratch,
        "INSERT INTO ap.InvoiceLine (InvoiceId, LineNumber, [Description], Quantity, UnitPriceLcy, NetAmount, TaxRate, AccountKey, "
        "DepartmentKey, RegionKey) SELECT ?, 1, 'TEST line', 1, 1000, 800.00, 0.19, a.AccountKey, a.DepartmentKey, 1 FROM demo.Account a "
        "WHERE a.AccountCode = '6240'", invoice,
    )
    scratch.commit()
    lines = entry_lines(scratch, post(scratch, invoice, session))
    assert lines == [
        ("6240", Decimal("800.00"), Decimal("0.00")),
        ("1420", Decimal("152.00"), Decimal("0.00")),
        ("2010", Decimal("0.00"), Decimal("952.00")),
    ]
    # a multiplied amount (1190 x 1.25 = 1487.50) is rejected by the table itself
    with pytest.raises(pyodbc.Error):
        helpers.execute(
            scratch,
            "INSERT INTO ap.Invoice (InvoiceNumber, VendorId, InvoiceDate, Currency, NetAmountLcy, TaxAmountLcy, GrossAmountLcy, FxRate, "
            "GrossAmount, [Status], [Source], SessionId) VALUES ('TEST-FX-2', ?, ?, 'USD', 1000, 190, 1190, 1.25, 1487.50, 'Draft', 'Upload', ?)",
            vendor_id, helpers.as_of(scratch), session,
        )
    scratch.rollback()
