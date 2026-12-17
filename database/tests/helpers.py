"""Helpers for the database tests: temporary rows (all named TEST ...) that are removed after every test."""

import datetime as dt
import json
import re
import uuid
from decimal import Decimal

import guards
import sample_engine

TEST_PREFIX = "TEST"


def execute(conn, sql, *params):
    cursor = conn.cursor()
    cursor.execute(sql, *params)
    return cursor


def execute_returning(conn, sql, *params):
    """INSERT ... OUTPUT INSERTED.<key> ... VALUES: a table with a trigger (ap.Invoice, plan.ForecastVersion) does not allow
    OUTPUT without INTO, so the key goes through a table variable. Returns the cursor positioned on the key row."""
    sql = re.sub(r"OUTPUT INSERTED\.(\w+)", lambda m: f"OUTPUT INSERTED.{m.group(1)} INTO @new", sql)
    cursor = conn.cursor()
    cursor.execute("SET NOCOUNT ON; DECLARE @new TABLE (Id INT); " + sql + "; SELECT Id FROM @new", *params)
    return cursor


def purge(conn):
    """Remove every row the tests created (children first). Seed rows are never touched."""
    conn.rollback()
    c = conn.cursor()
    c.execute("DROP TABLE IF EXISTS #t")
    c.execute("SELECT InvoiceId INTO #t FROM ap.Invoice WHERE InvoiceNumber LIKE 'TEST-%'")
    with guards.invoice_triggers_disabled(conn):  # test invoices were posted, so the guard triggers would stop the delete
        c.execute("DELETE jl FROM ap.JournalLine jl JOIN ap.JournalEntry je ON je.JournalEntryId = jl.JournalEntryId JOIN #t ON #t.InvoiceId = je.InvoiceId")
        c.execute("DELETE je FROM ap.JournalEntry je JOIN #t ON #t.InvoiceId = je.InvoiceId")
        c.execute("DELETE l FROM ap.InvoiceLine l JOIN #t ON #t.InvoiceId = l.InvoiceId")
        c.execute("DELETE i FROM ap.Invoice i JOIN #t ON #t.InvoiceId = i.InvoiceId")
    c.execute("DELETE FROM ap.Vendor WHERE VendorName LIKE 'TEST %' AND IsSeed = 0")
    c.execute("SELECT VersionId FROM [plan].ForecastVersion WHERE VersionName LIKE 'TEST %' AND IsSeed = 0")
    for (version_id,) in c.fetchall():
        c.execute("EXEC [plan].usp_RemovePublishedRows @VersionId = ?", version_id)
        c.execute("DELETE FROM [plan].Acknowledgement WHERE VersionId = ?", version_id)
        c.execute("DELETE FROM [plan].Adjustment WHERE VersionId = ?", version_id)
        c.execute("DELETE FROM [plan].DriverSet WHERE VersionId = ?", version_id)
        c.execute("DELETE FROM [plan].ForecastVersion WHERE VersionId = ?", version_id)
    c.execute("DELETE FROM app.Session WHERE IpHash = 'test'")
    conn.commit()


def as_of(conn) -> dt.date:
    return execute(conn, "SELECT ActualsThrough FROM demo.SyntheticDataNotice").fetchone()[0]


def as_of_key(conn) -> int:
    value = as_of(conn)
    return value.year * 10000 + value.month * 100 + value.day


def new_session(conn) -> str:
    row = execute(conn, "INSERT INTO app.Session (IpHash, TurnstileOk) OUTPUT INSERTED.SessionId VALUES ('test', 1)").fetchone()
    conn.commit()
    return str(row[0])


def free_official_month(conn) -> dt.date:
    """The newest closed month-end that has no official version: the database allows one per month (V019)."""
    return execute(conn, "SELECT MAX(d.[Date]) FROM demo.[Date] d CROSS JOIN demo.SyntheticDataNotice n WHERE d.IsMonthEnd = 1 "
                         "AND d.[Date] <= n.ActualsThrough AND NOT EXISTS (SELECT 1 FROM [plan].ForecastVersion v "
                         "WHERE v.IsOfficial = 1 AND v.AsOfDate = d.[Date])").fetchone()[0]


def draft_version(conn, session_id, name, *, official=False, seed=False) -> int:
    row = execute_returning(
        conn,
        "INSERT INTO [plan].ForecastVersion (VersionName, AsOfDate, [Status], ForecastCase, SessionId, IsOfficial, IsSeed) "
        "OUTPUT INSERTED.VersionId VALUES (?, ?, N'Draft', N'Base', ?, ?, ?)",
        name, free_official_month(conn) if official else as_of(conn), None if official else session_id, int(official), int(seed),
    ).fetchone()
    conn.commit()
    return row[0]


def payload_for(conn, version_id, usage_adjustment=0.0) -> dict:
    version_as_of = execute(conn, "SELECT AsOfDate FROM [plan].ForecastVersion WHERE VersionId = ?", version_id).fetchone()[0]
    history = sample_engine.load_history(conn.cursor(), version_as_of.year * 10000 + version_as_of.month * 100 + version_as_of.day)
    return sample_engine.build_payload(history, version_id, "Base", usage_adjustment)


def publish(conn, version_id, session_id, payload, by="Tester"):
    cursor = execute(conn, "EXEC [plan].usp_PublishVersion @VersionId = ?, @SessionId = ?, @PayloadJson = ?, @PublishedBy = ?",
                     version_id, session_id, json.dumps(payload), by)
    row = cursor.fetchone()
    conn.commit()
    return tuple(Decimal(str(x)) for x in row)


def vendor(conn, currency="EUR") -> int:
    row = execute(conn, "INSERT INTO ap.Vendor (VendorName, NormalizedName, Country, Currency, DefaultAccountCode, IsSeed) "
                        "OUTPUT INSERTED.VendorId VALUES (?, ?, 'Germany', ?, '6240', 0)",
                  f"TEST Vendor {uuid.uuid4().hex[:6]}", f"test vendor {uuid.uuid4().hex}", currency).fetchone()
    conn.commit()
    return row[0]


def draft_invoice(conn, session_id, *, source="Upload", unbalanced=False, vendor_id=None) -> int:
    """An EUR draft: two lines (1000.00 + 500.00 net) and 19% tax, gross 1785.00."""
    vendor_id = vendor_id or vendor(conn)
    line2 = Decimal("500.00") + (Decimal("5.00") if unbalanced else 0)
    row = execute_returning(
        conn,
        "INSERT INTO ap.Invoice (InvoiceNumber, VendorId, InvoiceDate, Currency, NetAmountLcy, TaxAmountLcy, GrossAmountLcy, FxRate, "
        "GrossAmount, [Status], [Source], SessionId) OUTPUT INSERTED.InvoiceId VALUES (?, ?, ?, 'EUR', 1500, 285, 1785, 1, 1785, 'Draft', ?, ?)",
        f"TEST-{uuid.uuid4().hex[:8]}", vendor_id, as_of(conn), source, session_id,
    ).fetchone()
    invoice_id = row[0]
    for number, (code, net) in enumerate((("6240", Decimal("1000.00")), ("6220", line2)), start=1):
        execute(
            conn,
            "INSERT INTO ap.InvoiceLine (InvoiceId, LineNumber, [Description], Quantity, UnitPriceLcy, NetAmount, TaxRate, AccountKey, "
            "DepartmentKey, RegionKey) SELECT ?, ?, 'TEST line', 1, ?, ?, 0.19, a.AccountKey, a.DepartmentKey, 1 FROM demo.Account a "
            "WHERE a.AccountCode = ?", invoice_id, number, net, net, code,
        )
    conn.commit()
    return invoice_id


def today_is_in_the_open_period(conn) -> bool:
    today = dt.datetime.now(dt.UTC).date()
    key = today.year * 10000 + today.month * 100 + today.day
    in_dates = execute(conn, "SELECT COUNT(*) FROM demo.[Date] WHERE DateKey = ?", key).fetchone()[0] == 1
    return in_dates and today > as_of(conn)


# ------------------------------------------------------------------------------------------------ the job image (milestone 3.3)
def job_image_copy_lines():
    """(sources, destination) of every COPY line of database/jobs/Dockerfile, line continuations joined."""
    from pathlib import Path

    dockerfile = Path(__file__).resolve().parent.parent / "jobs" / "Dockerfile"
    text = dockerfile.read_text(encoding="utf-8").replace(chr(92) + chr(10), " ")
    out = []
    for line in text.splitlines():
        if line.startswith("COPY "):
            parts = line.split()[1:]
            out.append((parts[:-1], parts[-1]))
    return out


def stage_job_image(target):
    """Copy exactly the files the Dockerfile copies into target/database/..., like the image's /app. Returns target/database."""
    from pathlib import Path

    repo = Path(__file__).resolve().parent.parent.parent
    app = Path(target) / "database"
    for sources, destination in job_image_copy_lines():
        folder = app / destination.rstrip("/") if destination.endswith("/") else (app / destination).parent
        folder.mkdir(parents=True, exist_ok=True)
        for source in sources:
            (folder / Path(source).name).write_bytes((repo / source).read_bytes())
    return app
