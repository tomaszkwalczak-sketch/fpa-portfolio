"""Temporary visitor-upload invoice for the Power BI privacy test (milestone 2.3).

    database/.venv/Scripts/python powerbi/tests/privacy_upload_fixture.py add      # posts one Upload invoice
    database/.venv/Scripts/python powerbi/tests/privacy_upload_fixture.py remove   # deletes it again

It works ONLY on the scratch copy `FinanceHub_seed` and refuses any other database (never `FinanceHub`, never `FinanceAnalytics`).
Every row it creates is named TEST... so `remove` can find it: vendor "TEST Privacy Vendor Ltd" (not a seed vendor), invoice number
"TEST-PRIVACY-7788", line description "TEST secret description", AI reason "TEST secret AI reason". The report must show none of
these texts: the vendor reads "Visitor upload", the number "...7788", the description and the reason "hidden for privacy".
"""

import os
import sys

import pyodbc

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "database", "tools")))
import guards  # noqa: E402

DATABASE = "FinanceHub_seed"
CONN = ("Driver={ODBC Driver 18 for SQL Server};Server=localhost;Database=" + DATABASE +
        ";Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=yes")
VENDOR = "TEST Privacy Vendor Ltd"
NUMBER = "TEST-PRIVACY-7788"
IP_HASH = "test-privacy"


def connect():
    conn = pyodbc.connect(CONN, autocommit=False)
    name = conn.cursor().execute("SELECT DB_NAME()").fetchone()[0]
    if name != DATABASE:
        raise SystemExit(f"refusing to run on {name}: this fixture is for {DATABASE} only")
    return conn


def add():
    conn = connect()
    c = conn.cursor()
    c.execute("SET NOCOUNT ON; INSERT INTO app.Session (IpHash, TurnstileOk) OUTPUT INSERTED.SessionId VALUES (?, 1)", IP_HASH)
    session = c.fetchone()[0]
    c.execute("SET NOCOUNT ON; INSERT INTO ap.Vendor (VendorName, NormalizedName, Country, Currency, DefaultAccountCode, IsSeed) "
              "OUTPUT INSERTED.VendorId VALUES (?, ?, 'Germany', 'EUR', '6240', 0)", VENDOR, VENDOR.lower())
    vendor = c.fetchone()[0]
    c.execute("SET NOCOUNT ON; DECLARE @new TABLE (Id INT); "
              "INSERT INTO ap.Invoice (InvoiceNumber, VendorId, InvoiceDate, Currency, NetAmountLcy, TaxAmountLcy, GrossAmountLcy, FxRate, GrossAmount, "
              "[Status], [Source], SessionId, ExtractionConfidence, ProcessingSeconds, AiCostUsd) "
              "OUTPUT INSERTED.InvoiceId INTO @new VALUES (?, ?, CAST(GETUTCDATE() AS date), 'EUR', 1500, 285, 1785, 1, 1785, 'Draft', 'Upload', ?, 0.88, 6.5, 0.02); "
              "SELECT Id FROM @new", NUMBER, vendor, session)
    invoice = c.fetchone()[0]
    for number, code, net in ((1, "6240", 1000), (2, "6220", 500)):
        c.execute("INSERT INTO ap.InvoiceLine (InvoiceId, LineNumber, [Description], Quantity, UnitPriceLcy, NetAmount, TaxRate, AccountKey, DepartmentKey, "
                  "RegionKey, CodingConfidence, CodingReason, CodingChangedByUser) SELECT ?, ?, 'TEST secret description', 1, ?, ?, 0.19, a.AccountKey, "
                  "a.DepartmentKey, 1, 0.9, 'TEST secret AI reason', 0 FROM demo.Account a WHERE a.AccountCode = ?", invoice, number, net, net, code)
    conn.commit()
    c.execute("EXEC [ap].usp_PostInvoice @InvoiceId = ?, @SessionId = ?", invoice, session)
    c.fetchall()
    conn.commit()
    print(f"added invoice {invoice} (Upload, posted) to {DATABASE}")


def remove():
    conn = connect()
    c = conn.cursor()
    c.execute("DROP TABLE IF EXISTS #t")
    # no parameter here: a parameterised statement runs in its own scope and the temp table would vanish
    c.execute(f"SELECT InvoiceId INTO #t FROM ap.Invoice WHERE InvoiceNumber = N'{NUMBER}'")
    with guards.invoice_triggers_disabled(conn):
        c.execute("DELETE jl FROM ap.JournalLine jl JOIN ap.JournalEntry je ON je.JournalEntryId = jl.JournalEntryId JOIN #t ON #t.InvoiceId = je.InvoiceId")
        c.execute("DELETE je FROM ap.JournalEntry je JOIN #t ON #t.InvoiceId = je.InvoiceId")
        c.execute("DELETE l FROM ap.InvoiceLine l JOIN #t ON #t.InvoiceId = l.InvoiceId")
        c.execute("DELETE i FROM ap.Invoice i JOIN #t ON #t.InvoiceId = i.InvoiceId")
    c.execute("DELETE FROM ap.Vendor WHERE VendorName = ? AND IsSeed = 0", VENDOR)
    c.execute("DELETE FROM app.Session WHERE IpHash = ?", IP_HASH)
    conn.commit()
    left = c.execute("SELECT (SELECT COUNT(*) FROM ap.Invoice WHERE InvoiceNumber = ?) + (SELECT COUNT(*) FROM ap.Vendor WHERE VendorName = ?)",
                     NUMBER, VENDOR).fetchone()[0]
    total = c.execute("SELECT COUNT(*) FROM ap.Invoice").fetchone()[0]
    print(f"removed; test rows left: {left}; invoices in {DATABASE}: {total}")


if __name__ == "__main__":
    {"add": add, "remove": remove}[sys.argv[1]]()
