"""INV-01 to INV-04 (milestone I1, migration V022): the four posting cases, the approval limit, vendor clean-up and the masked "Shown" columns."""

import datetime as dt
import uuid
from decimal import Decimal

import helpers
import pytest
from conftest import fetch_all

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip these modules
pytestmark = pytest.mark.db

D = Decimal
ZERO, ONE, VAT19 = D("0"), D("1"), D("0.19")


@pytest.fixture
def today(scratch):
    if not helpers.today_is_in_the_open_period(scratch):
        pytest.skip("today is outside the open period of the demo Date table")
    return dt.datetime.now(dt.UTC).date()


def make_invoice(conn, session, lines, *, tax=ZERO, vat="Deductible", paid_by="Company", doc_type="Invoice", source="Upload",
                 vendor_id=None, rate=VAT19, number=None, currency="EUR", fx=ONE, net_lcy=None):
    """A EUR draft. `lines` is a list of (account code, net). The gross is the net plus `tax`."""
    vendor_id = vendor_id or helpers.vendor(conn)
    net = sum(n for _, n in lines)
    net_header = net_lcy if net_lcy is not None else net  # the header, in the invoice currency
    invoice_id = helpers.execute_returning(
        conn,
        "INSERT INTO ap.Invoice (InvoiceNumber, VendorId, InvoiceDate, Currency, NetAmountLcy, TaxAmountLcy, GrossAmountLcy, FxRate, GrossAmount, "
        "[Status], [Source], SessionId, DocType, PaidBy, VatTreatment) OUTPUT INSERTED.InvoiceId "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Draft', ?, ?, ?, ?, ?)",
        number or f"TEST-{uuid.uuid4().hex[:8]}", vendor_id, helpers.as_of(conn), currency, net_header, tax, net_header + tax,
        fx, round((net_header + tax) / fx, 2), source, session,
        doc_type, paid_by, vat,
    ).fetchone()[0]
    for number_, (code, amount) in enumerate(lines, start=1):
        helpers.execute(
            conn,
            "INSERT INTO ap.InvoiceLine (InvoiceId, LineNumber, [Description], Quantity, UnitPriceLcy, NetAmount, TaxRate, AccountKey, DepartmentKey, "
            "RegionKey, CodingReason) SELECT ?, ?, 'TEST line', 1, ?, ?, ?, a.AccountKey, a.DepartmentKey, 1, 'TEST reason' "
            "FROM demo.Account a WHERE a.AccountCode = ?", invoice_id, number_, amount, amount, rate, code,
        )
    conn.commit()
    return invoice_id


def post(conn, invoice_id, session):
    entry = helpers.execute(conn, "EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = ?", invoice_id, session).fetchone()[0]
    conn.commit()
    return entry


def journal(conn, entry):
    return [(c, d, cr) for c, d, cr in fetch_all(conn, "SELECT LedgerAccountCode, Debit, Credit FROM ap.JournalLine WHERE JournalEntryId = ? ORDER BY LineNumber", entry)]


def assert_balanced(lines):
    assert sum(d for _, d, _ in lines) == sum(c for _, _, c in lines)


# ---------------------------------------------------------------- INV-01 the four posting cases
def test_domestic_deductible_vat_is_unchanged(scratch, today):
    session = helpers.new_session(scratch)
    lines = journal(scratch, post(scratch, make_invoice(scratch, session, [("6240", D("1000.00"))], tax=D("230.00"), rate=D("0.23")), session))
    assert lines == [("6240", D("1000.00"), D("0")), ("1420", D("230.00"), D("0")), ("2010", D("0"), D("1230.00"))]


def test_non_deductible_vat_goes_to_the_cost_and_the_rest_to_the_last_line(scratch, today):
    session = helpers.new_session(scratch)
    invoice = make_invoice(scratch, session, [("6050", D("33.33")), ("6050", D("33.33")), ("6050", D("33.34"))], tax=D("8.00"),
                           vat="NonDeductible", paid_by="Employee", doc_type="Receipt", rate=D("0.08"))
    lines = journal(scratch, post(scratch, invoice, session))
    assert [a for a, _, _ in lines] == ["6050", "6050", "6050", "2310"], "no 1420 line, the payable is the employee"
    assert sum(d for _, d, _ in lines) == D("108.00") and lines[-1] == ("2310", D("0"), D("108.00"))
    assert_balanced(lines)


def test_reverse_charge_posts_vat_both_ways_and_pays_only_the_net(scratch, today):
    session = helpers.new_session(scratch)
    invoice = make_invoice(scratch, session, [("6240", D("3700.00"))], vat="ReverseCharge", rate=D("0.23"))
    lines = journal(scratch, post(scratch, invoice, session))
    assert lines == [("6240", D("3700.00"), D("0")), ("1420", D("851.00"), D("0")), ("2220", D("0"), D("851.00")), ("2010", D("0"), D("3700.00"))]
    assert_balanced(lines)


def test_employee_receipt_with_deductible_vat_credits_2310(scratch, today):
    session = helpers.new_session(scratch)
    invoice = make_invoice(scratch, session, [("6050", D("1200.00"))], tax=D("276.00"), paid_by="Employee", doc_type="Receipt", rate=D("0.23"))
    lines = journal(scratch, post(scratch, invoice, session))
    assert lines == [("6050", D("1200.00"), D("0")), ("1420", D("276.00"), D("0")), ("2310", D("0"), D("1476.00"))]


def test_a_reverse_charge_invoice_that_shows_vat_is_rejected(scratch, today):
    session = helpers.new_session(scratch)
    invoice = make_invoice(scratch, session, [("6240", D("100.00"))], tax=D("23.00"), vat="ReverseCharge", rate=D("0.23"))
    with pytest.raises(pyodbc.Error, match="50117"):
        post(scratch, invoice, session)
    scratch.rollback()


def test_reversal_of_each_new_case_nets_to_zero(scratch, today):
    session = helpers.new_session(scratch)
    invoice = make_invoice(scratch, session, [("6240", D("3700.00"))], vat="ReverseCharge", rate=D("0.23"))
    post(scratch, invoice, session)
    entry = helpers.execute(scratch, "EXEC [ap].usp_ReverseInvoice @InvoiceId = ?, @SessionId = ?, @Reason = 'TEST'", invoice, session).fetchone()[0]
    scratch.commit()
    assert_balanced(journal(scratch, entry))
    net = fetch_all(scratch, "SELECT LedgerAccountCode, SUM(Debit - Credit) FROM ap.JournalLine jl JOIN ap.JournalEntry je ON je.JournalEntryId = jl.JournalEntryId "
                             "WHERE je.InvoiceId = ? GROUP BY LedgerAccountCode", invoice)
    assert all(v == 0 for _, v in net)


# ---------------------------------------------------------------- INV-02 approval limit
def test_a_visitor_invoice_above_the_limit_is_rejected_and_nothing_is_posted(scratch, today):
    session = helpers.new_session(scratch)
    invoice = make_invoice(scratch, session, [("6240", D("50000.01"))])
    with pytest.raises(pyodbc.Error, match="management board sign-off"):
        post(scratch, invoice, session)
    scratch.rollback()
    assert fetch_all(scratch, "SELECT [Status] FROM ap.Invoice WHERE InvoiceId = ?", invoice)[0][0] == "Draft"
    assert fetch_all(scratch, "SELECT COUNT(*) FROM ap.JournalEntry WHERE InvoiceId = ?", invoice)[0][0] == 0


def test_exactly_the_limit_posts_and_the_limit_is_a_setting(scratch, today):
    session = helpers.new_session(scratch)
    assert post(scratch, make_invoice(scratch, session, [("6240", D("50000.00"))]), session)
    helpers.execute(scratch, "UPDATE [plan].Setting SET SettingValue = '1000' WHERE SettingKey = 'Ap.ApprovalLimitEur'")
    scratch.commit()
    try:
        with pytest.raises(pyodbc.Error, match="EUR 1,000 require"):
            post(scratch, make_invoice(scratch, session, [("6240", D("1000.01"))]), session)
        scratch.rollback()
    finally:
        helpers.execute(scratch, "UPDATE [plan].Setting SET SettingValue = '50000' WHERE SettingKey = 'Ap.ApprovalLimitEur'")
        scratch.commit()


def test_a_seed_invoice_is_exempt_from_the_limit(scratch, today):
    session = helpers.new_session(scratch)
    invoice = make_invoice(scratch, session, [("6240", D("60000.00"))], source="Seed")
    assert post(scratch, invoice, session)  # db_owner posting a seed invoice


def test_the_limit_uses_the_net_in_eur_at_the_invoice_rate_and_lines_cannot_understate_it(scratch, today):
    session = helpers.new_session(scratch)
    # USD 54,000 net at 1.08 USD per EUR = EUR 50,000.00 exactly: posts. USD 54,000.01 = EUR 50,000.01: rejected.
    ok = make_invoice(scratch, session, [("6240", D("50000.00"))], currency="USD", fx=D("1.08"), net_lcy=D("54000.00"))
    assert post(scratch, ok, session)
    over = make_invoice(scratch, session, [("6240", D("50000.00"))], currency="USD", fx=D("1.08"), net_lcy=D("54000.54"))
    with pytest.raises(pyodbc.Error, match="management board sign-off"):
        post(scratch, over, session)
    scratch.rollback()
    # Lines that add up to only EUR 100 under a header of USD 60,000 (EUR 55,555.56) do not get under the limit.
    understated = make_invoice(scratch, session, [("6240", D("100.00"))], currency="USD", fx=D("1.08"), net_lcy=D("60000.00"))
    with pytest.raises(pyodbc.Error, match="management board sign-off"):
        post(scratch, understated, session)
    scratch.rollback()


# ---------------------------------------------------------------- INV-03 clean-up of visitor vendors
def test_cleanup_removes_orphaned_visitor_vendors_and_keeps_seed_and_shared_ones(scratch):
    session = helpers.new_session(scratch)
    orphan, shared = helpers.vendor(scratch), helpers.vendor(scratch)
    old = make_invoice(scratch, session, [("6240", D("10.00"))], vendor_id=orphan)
    old_shared = make_invoice(scratch, session, [("6240", D("10.00"))], vendor_id=shared)
    make_invoice(scratch, session, [("6240", D("10.00"))], vendor_id=shared)  # a fresh invoice keeps the shared vendor alive
    seed_vendor = fetch_all(scratch, "SELECT TOP 1 VendorId FROM ap.Vendor WHERE IsSeed = 1")[0][0]
    old_on_seed_vendor = make_invoice(scratch, session, [("6240", D("10.00"))], vendor_id=seed_vendor)
    helpers.execute(scratch, "UPDATE ap.Invoice SET CreatedAtUtc = DATEADD(DAY, -40, SYSUTCDATETIME()) WHERE InvoiceId IN (?, ?, ?)",
                    old, old_shared, old_on_seed_vendor)
    scratch.commit()
    row = helpers.execute(scratch, "EXEC [ap].usp_Cleanup").fetchone()
    scratch.commit()
    assert row.InvoicesDeleted == 3 and row.VendorsDeleted == 1
    alive = {v: fetch_all(scratch, "SELECT COUNT(*) FROM ap.Vendor WHERE VendorId = ?", v)[0][0] for v in (orphan, shared, seed_vendor)}
    assert alive == {orphan: 0, shared: 1, seed_vendor: 1}


def test_cleanup_leaves_a_vendor_that_never_had_an_invoice(scratch):
    lonely = helpers.vendor(scratch)
    helpers.execute(scratch, "EXEC [ap].usp_Cleanup").fetchone()
    scratch.commit()
    assert fetch_all(scratch, "SELECT COUNT(*) FROM ap.Vendor WHERE VendorId = ?", lonely)[0][0] == 1


def test_role_invoices_creates_a_visitor_vendor_only_through_the_procedure(scratch, role_user):
    norm = f"test vendor app {uuid.uuid4().hex}"
    with role_user("role_invoices") as cursor:
        with pytest.raises(pyodbc.Error, match="denied"):
            cursor.execute("INSERT INTO ap.Vendor (VendorName, NormalizedName, Country, Currency, IsSeed) VALUES ('TEST Vendor x', ?, 'Poland', 'EUR', 1)", norm)
        scratch.rollback()
        first = cursor.execute("EXEC [ap].usp_EnsureVendor 'TEST Vendor app', ?, 'Poland', 'EUR', '6240'", norm).fetchone()[0]
        second = cursor.execute("EXEC [ap].usp_EnsureVendor 'TEST Vendor app', ?, 'Poland', 'EUR', '6240'", norm).fetchone()[0]
        scratch.commit()
    assert first == second, "the same normalised name gives the same vendor"
    assert fetch_all(scratch, "SELECT IsSeed, Currency FROM ap.Vendor WHERE VendorId = ?", first)[0].IsSeed is False


# ---------------------------------------------------------------- INV-04 masking at the source
def test_shown_columns_mask_uploads_and_show_seed_text(scratch, today):
    session = helpers.new_session(scratch)
    upload = make_invoice(scratch, session, [("6240", D("100.00"))], number="TEST-ABCD7731")
    seed = make_invoice(scratch, session, [("6240", D("100.00"))], source="Seed", number="TEST-SEED0042")
    post(scratch, upload, session)
    post(scratch, seed, session)
    got = {k: tuple(r) for k, *r in fetch_all(scratch, "SELECT InvoiceKey, VendorNameShown, InvoiceNumberShown FROM rpt.ApInvoice WHERE InvoiceKey IN (?, ?)", upload, seed)}
    assert got[upload] == ("Visitor upload", "... 7731")
    assert got[seed][1] == "TEST-SEED0042" and got[seed][0].startswith("TEST ")
    lines = {k: tuple(r) for k, *r in fetch_all(scratch, "SELECT InvoiceKey, DescriptionShown, CodingReasonShown FROM rpt.ApInvoiceLine WHERE InvoiceKey IN (?, ?)", upload, seed)}
    assert lines[upload] == ("(hidden)", "(hidden)") and lines[seed] == ("TEST line", "TEST reason")


def test_a_vendor_made_by_uploads_shows_as_visitor_upload_and_a_seed_vendor_by_name(scratch):
    visitor = helpers.vendor(scratch)
    rows = dict(fetch_all(scratch, "SELECT VendorKey, VendorNameShown FROM rpt.ApVendor WHERE VendorKey = ? OR IsSeed = 1", visitor))
    assert rows[visitor] == "Visitor upload"
    assert all(name != "Visitor upload" for key, name in rows.items() if key != visitor)


def test_open_invoices_hides_upload_text_and_leaves_out_employee_receipts(scratch, today):
    session = helpers.new_session(scratch)
    invoice = make_invoice(scratch, session, [("6240", D("100.00"))], number="TEST-OPEN5566")
    receipt = make_invoice(scratch, session, [("6050", D("50.00"))], paid_by="Employee", doc_type="Receipt")
    post(scratch, invoice, session)
    post(scratch, receipt, session)
    rows = {k: tuple(r) for k, *r in fetch_all(scratch, "SELECT InvoiceKey, VendorNameShown, InvoiceNumberShown FROM rpt.OpenInvoices WHERE InvoiceKey IN (?, ?)", invoice, receipt)}
    assert rows == {invoice: ("Visitor upload", "... 5566")}, "the receipt is not an open vendor invoice"


def test_new_accounts_reach_the_report_views(scratch, today):
    codes = {r[0] for r in fetch_all(scratch, "SELECT LedgerAccountCode FROM rpt.LedgerAccount WHERE AccountClass = 'Balance sheet'")}
    assert {"1010", "1420", "2010", "2220", "2310"} <= codes
