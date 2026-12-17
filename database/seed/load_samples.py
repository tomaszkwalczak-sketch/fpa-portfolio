"""Load the sample data: plan.Setting, 3 official published versions, 12 vendors and 40 invoices (all marked as seed).

Usage (from the ``database`` folder, after migrations and ``python seed/load_seed.py``)::

    python seed/load_samples.py            # refuses if sample rows already exist
    python seed/load_samples.py --reload   # removes the sample rows first, then loads again

* The 3 versions ("FC <Mon-YY of the first forecast month>") are built from the actual history up to 3, 2 and 1 months
  before the current as-of month, by a simple driver set (sample_engine.py), and published through
  plan.usp_PublishVersion, so rpt.ForecastAccuracy has real rows.
* Invoices use fictional vendors, EUR / USD / GBP with the month-end rate from demo.FxRate, are posted through
  ap.usp_PostInvoice inside the open period, and 2 of them are reversed. The original invoice date is kept separately.
* Nothing is hard-coded to a month: dates are derived from demo.SyntheticDataNotice.ActualsThrough.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import derive_new_tables as derive
import sample_engine
import seedlib
from load_settings import load_settings

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import guards  # noqa: E402
import migrate  # noqa: E402

CENT = Decimal("0.01")
OFFICIAL_COMMENT = "Official monthly forecast: statistical baseline + driver assumptions"   # comment of every official version (seed and monthly job)
# Non-payroll accounts an invoice line can be coded to.
INVOICE_ACCOUNTS = ["5010", "5030", "6040", "6050", "6120", "6220", "6230", "6240"]
# (name, country, currency, default account code)
VENDORS = [
    ("Cloudline Hosting GmbH", "Germany", "EUR", "5010"),
    ("Brightdesk Software Ltd", "United Kingdom", "GBP", "6240"),
    ("Stackforge Cloud Inc", "United States", "USD", "5010"),
    ("Quillpoint Legal LLP", "United Kingdom", "GBP", "6220"),
    ("Meridian Events BV", "Netherlands", "EUR", "6050"),
    ("Northgate Facilities GmbH", "Germany", "EUR", "6230"),
    ("Pixelwave Media Ltd", "United Kingdom", "GBP", "6040"),
    ("Datasprocket Licensing Inc", "United States", "USD", "5030"),
    ("Ledgerline Audit and Tax SA", "France", "EUR", "6220"),
    ("Toolbench Dev Tools Inc", "United States", "USD", "6120"),
    ("Campfire Travel Co", "United States", "USD", "6050"),
    ("Harborview Workspaces Ltd", "Ireland", "EUR", "6230"),
]
TAX_RATE = {
    "Germany": "0.19",
    "United Kingdom": "0.20",
    "United States": "0.00",
    "Netherlands": "0.21",
    "France": "0.20",
    "Ireland": "0.23",
}
PRICE_RANGE = {  # unit price range in the invoice currency
    "5010": (2000, 9000), "5030": (1500, 7000), "6040": (1000, 9000), "6050": (150, 1800),
    "6120": (300, 4000), "6220": (2500, 15000), "6230": (3000, 12000), "6240": (200, 2500),
}  # fmt: skip
DESCRIPTION = {
    "5010": "Cloud hosting and infrastructure", "5030": "Third-party software licences", "6040": "Marketing programme",
    "6050": "Travel and event costs", "6120": "Developer tools and cloud", "6220": "Professional fees",
    "6230": "Rent and facilities", "6240": "Software subscription",
}  # fmt: skip
REVERSAL_INDEXES = (8, 26)
REVERSAL_REASONS = ("Duplicate invoice received", "Booked against the wrong vendor")
VERSION_ADJUSTMENTS = {
    3: Decimal("2.0"),
    2: Decimal("-1.5"),
    1: Decimal("1.0"),
}  # months back from as-of -> usage revenue adjustment %


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def split_cents(total: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """Split an amount over weights so the parts add up to the total exactly (largest remainder)."""
    cents = int((total * 100).to_integral_value())
    weight_sum = sum(weights)
    raw = [Decimal(cents) * w / weight_sum for w in weights]
    parts = [int(x) for x in raw]
    order = sorted(range(len(raw)), key=lambda i: (-(raw[i] - parts[i]), i))
    for i in order[: cents - sum(parts)]:
        parts[i] += 1
    return [Decimal(p) / 100 for p in parts]


def normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def sample_rows_exist(cursor) -> bool:
    cursor.execute(
        "SELECT (SELECT COUNT(*) FROM [ap].[Vendor] WHERE IsSeed = 1) + (SELECT COUNT(*) FROM [ap].[Invoice] WHERE [Source] = N'Seed') "
        "+ (SELECT COUNT(*) FROM [plan].[ForecastVersion] WHERE IsSeed = 1)"
    )
    return cursor.fetchone()[0] > 0


def remove_samples(cursor) -> None:
    """Delete the rows this loader created (children first)."""
    cursor.execute("SELECT InvoiceId INTO #seed_invoices FROM [ap].[Invoice] WHERE [Source] = N'Seed'")
    with guards.invoice_triggers_disabled(cursor.connection):  # posted invoices are protected by triggers (V011)
        cursor.execute(
            "DELETE jl FROM [ap].[JournalLine] jl JOIN [ap].[JournalEntry] je ON je.JournalEntryId = jl.JournalEntryId "
            "JOIN #seed_invoices s ON s.InvoiceId = je.InvoiceId"
        )
        cursor.execute("DELETE je FROM [ap].[JournalEntry] je JOIN #seed_invoices s ON s.InvoiceId = je.InvoiceId")
        cursor.execute("DELETE l FROM [ap].[InvoiceLine] l JOIN #seed_invoices s ON s.InvoiceId = l.InvoiceId")
        cursor.execute("DELETE i FROM [ap].[Invoice] i JOIN #seed_invoices s ON s.InvoiceId = i.InvoiceId")
    cursor.execute("DELETE FROM [ap].[Vendor] WHERE IsSeed = 1")
    cursor.execute("SELECT VersionId FROM [plan].[ForecastVersion] WHERE IsSeed = 1")
    for (version_id,) in cursor.fetchall():
        cursor.execute("EXEC [plan].[usp_RemovePublishedRows] @VersionId = ?", version_id)
        cursor.execute("DELETE FROM [plan].[Acknowledgement] WHERE VersionId = ?", version_id)
        cursor.execute("DELETE FROM [plan].[Adjustment] WHERE VersionId = ?", version_id)
        cursor.execute("DELETE FROM [plan].[DriverSet] WHERE VersionId = ?", version_id)
        cursor.execute("DELETE FROM [plan].[ForecastVersion] WHERE VersionId = ?", version_id)


def insert_returning_id(cursor, sql: str, *params) -> int:
    """Run INSERT ... OUTPUT INSERTED.<key> ... VALUES and return the key. ap.Invoice and plan.ForecastVersion have triggers,
    and SQL Server does not allow OUTPUT without INTO on such tables, so the key goes through a table variable."""
    sql = re.sub(r"OUTPUT INSERTED\.(\w+)", lambda m: f"OUTPUT INSERTED.{m.group(1)} INTO @new", sql)
    cursor.execute("SET NOCOUNT ON; DECLARE @new TABLE (Id INT); " + sql + "; SELECT Id FROM @new", *params)
    return cursor.fetchone()[0]


def read_as_of(cursor) -> tuple[dt.date, int]:
    cursor.execute("SELECT ActualsThrough, RandomSeed FROM [demo].[SyntheticDataNotice]")
    as_of, seed = cursor.fetchone()
    return as_of, int(seed)


# ------------------------------------------------------------------------------------------ versions
def month_label(month_key: int) -> str:
    return dt.date(month_key // 10000, month_key // 100 % 100, 1).strftime("%b-%y")


def load_versions(conn, as_of: dt.date) -> list[int]:
    cursor = conn.cursor()
    as_of_key = as_of.year * 10000 + as_of.month * 100 + as_of.day
    created = []
    for months_back in sorted(VERSION_ADJUSTMENTS, reverse=True):  # oldest version first
        adjustment = VERSION_ADJUSTMENTS[months_back]
        version_as_of_key = sample_engine.shift(as_of_key, -months_back)
        version_as_of = dt.date.fromisoformat(sample_engine.iso(version_as_of_key))
        name = f"FC {month_label(sample_engine.shift(version_as_of_key, 1))}"
        version_id = insert_returning_id(
            cursor,
            "INSERT INTO [plan].[ForecastVersion] (VersionName, AsOfDate, [Status], ForecastCase, IsOfficial, IsSeed, Comment) "
            "OUTPUT INSERTED.VersionId VALUES (?, ?, N'Draft', N'Base', 1, 1, ?)",
            name,
            version_as_of,
            OFFICIAL_COMMENT,
        )
        history = sample_engine.load_history(cursor, version_as_of_key)
        payload = sample_engine.build_payload(history, version_id, "Base", float(adjustment) / 100)
        drivers = {
            "engine": sample_engine.ENGINE_VERSION,
            "method": "runrate x seasonality, ratios of the last 12 months",
            "usageAdjustmentPct": float(adjustment),
        }
        cursor.execute(
            "INSERT INTO [plan].[DriverSet] (VersionId, ScenarioId, ScenarioName, DriversJson) VALUES (?, N'base', N'Base', ?)",
            version_id,
            json.dumps(drivers),
        )
        cursor.execute(
            "INSERT INTO [plan].[Adjustment] (VersionId, ScenarioId, AccountCode, Scope, MonthsJson, AdjType, Unit, Amount, Spread, Comment, [Source]) "
            "VALUES (?, N'base', N'4020', NULL, ?, ?, N'pct', ?, N'perMonth', ?, N'Manual')",
            version_id,
            json.dumps(payload["months"]),
            "increase" if adjustment > 0 else "decrease",
            abs(adjustment),
            "Usage revenue adjusted for known customer behaviour (sample)",
        )
        cursor.execute(
            "EXEC [plan].[usp_PublishVersion] @VersionId = ?, @SessionId = NULL, @PayloadJson = ?, @PublishedBy = ?",
            version_id,
            json.dumps(payload),
            "System (seed)",
        )
        cursor.fetchall()
        # an official version is published a few days after its as-of month closes
        published_at = dt.datetime.combine(version_as_of + dt.timedelta(days=3), dt.time(6, 0))
        cursor.execute(
            "UPDATE [plan].[ForecastVersion] SET CreatedAtUtc = ?, UpdatedAtUtc = ?, PublishedAtUtc = ? WHERE VersionId = ?",
            published_at,
            published_at,
            published_at,
            version_id,
        )
        conn.commit()
        created.append(version_id)
    return created


def refresh_naive(conn) -> int:
    """Rewrite the Naive step values of the seed versions (Naive = the last actual month repeated).

    This is the one place that writes plan.PublishedStepValue directly instead of through plan.usp_PublishVersion
    (recorded in the contract change log): it touches only rows of versions marked IsSeed = 1, only Step = 'Naive',
    and it recomputes them from the history up to each version's own as-of month, exactly as the sample engine does.
    Returns the number of rows written.
    """
    cursor = conn.cursor()
    cursor.execute("SELECT VersionId, AsOfDate FROM [plan].[ForecastVersion] WHERE IsSeed = 1 AND [Status] = N'Published'")
    versions = cursor.fetchall()
    written = 0
    for version_id, version_as_of in versions:
        as_of_key = version_as_of.year * 10000 + version_as_of.month * 100 + version_as_of.day
        history = sample_engine.load_history(cursor, as_of_key)
        future = [sample_engine.shift(as_of_key, i + 1) for i in range(12)]
        for metric, values in sample_engine.naive_values(history, future).items():
            for month_key, value in zip(future, values, strict=True):
                cursor.execute(
                    "UPDATE [plan].[PublishedStepValue] SET [Value] = ? WHERE VersionId = ? AND DateKey = ? AND Metric = ? "
                    "AND Step = N'Naive'",
                    round(value, 2), version_id, month_key, metric,
                )
                if cursor.rowcount != 1:
                    conn.rollback()
                    raise RuntimeError(f"no Naive row for version {version_id}, {metric}, {month_key}")
                written += 1
    conn.commit()
    return written


# ------------------------------------------------------------------------------------------ invoices
def load_vendors(conn) -> list[dict]:
    cursor = conn.cursor()
    vendors = []
    for name, country, currency, account in VENDORS:
        cursor.execute(
            "INSERT INTO [ap].[Vendor] (VendorName, NormalizedName, Country, Currency, DefaultAccountCode, IsSeed) "
            "OUTPUT INSERTED.VendorId VALUES (?, ?, ?, ?, ?, 1)",
            name,
            normalise(name),
            country,
            currency,
            account,
        )
        vendors.append({"id": cursor.fetchone()[0], "name": name, "country": country, "currency": currency, "account": account})
    conn.commit()
    return vendors


def load_invoices(conn, vendors: list[dict], as_of: dt.date, seed: int, count: int = 40) -> None:
    cursor = conn.cursor()
    cursor.execute("SELECT AccountCode, AccountKey, DepartmentKey FROM [demo].[Account]")
    accounts = {code: (key, dept) for code, key, dept in cursor.fetchall()}
    cursor.execute("SELECT RegionKey FROM [demo].[Region] ORDER BY RegionKey")
    regions = [r[0] for r in cursor.fetchall()]
    fx_cache: dict[tuple[str, int], Decimal] = {}

    def fx_rate(currency: str, day: dt.date) -> Decimal:
        if currency == "EUR":
            return Decimal("1")
        key = (currency, seedlib.month_end_key(day.year, day.month))
        if key not in fx_cache:
            cursor.execute("SELECT RateToEur FROM [demo].[FxRate] WHERE Currency = ? AND DateKey = ?", currency, key[1])
            fx_cache[key] = Decimal(str(cursor.fetchone()[0]))
        return fx_cache[key]

    posted: list[tuple[int, dt.date]] = []
    line_counter = 0
    for i in range(count):
        rng = derive.stream(seed, "sample-invoice", i)
        vendor = vendors[(i * 5) % len(vendors)]
        invoice_date = as_of + dt.timedelta(days=rng.randint(-85, 45))  # the last 3 months and the open period
        posting_date = max(as_of + dt.timedelta(days=1 + i * 60 // count), invoice_date + dt.timedelta(days=1))
        fx = fx_rate(vendor["currency"], invoice_date)
        tax_rate = Decimal(TAX_RATE[vendor["country"]])
        lines = []
        for number in range(1, rng.choice([1, 2, 2, 3]) + 1):
            line_counter += 1
            ai_code = vendor["account"] if rng.random() < 0.8 else rng.choice(INVOICE_ACCOUNTS)
            final_code, changed = ai_code, 0
            if line_counter % 10 == 4:  # about 10% of the lines are recoded by the user
                final_code, changed = rng.choice([c for c in INVOICE_ACCOUNTS if c != ai_code]), 1
            low, high = PRICE_RANGE[ai_code]
            quantity = Decimal(rng.choice([1, 1, 1, 2, 5, 10, 12]))
            unit_price = money(Decimal(rng.randint(low * 100, high * 100)) / 100)
            confidence = Decimal(rng.randint(55, 90) if changed else rng.randint(78, 99)) / 100
            lines.append(
                {
                    "number": number,
                    "ai": ai_code,
                    "final": final_code,
                    "changed": changed,
                    "qty": quantity,
                    "unit": unit_price,
                    "net_lcy": money(quantity * unit_price),
                    "confidence": confidence,
                    "region": rng.choice(regions),
                }
            )
        net_lcy = sum(line["net_lcy"] for line in lines)
        tax_lcy = sum(money(line["net_lcy"] * tax_rate) for line in lines)
        gross_lcy = net_lcy + tax_lcy
        net_eur = money(net_lcy / fx)
        tax_eur = money(tax_lcy / fx)
        for line, eur in zip(lines, split_cents(net_eur, [line["net_lcy"] for line in lines]), strict=True):
            line["net_eur"] = eur
        gross_eur = net_eur + tax_eur
        number_text = f"INV-{normalise(vendor['name']).split()[0][:4].upper()}-{rng.randint(10000, 99999)}"
        created_at = dt.datetime.combine(posting_date - dt.timedelta(days=1), dt.time(8, 30))
        extraction = {"vendor": vendor["name"], "invoiceNumber": number_text, "currency": vendor["currency"], "lines": len(lines)}
        invoice_id = insert_returning_id(
            cursor,
            "INSERT INTO [ap].[Invoice] (InvoiceNumber, VendorId, InvoiceDate, DueDate, Currency, NetAmountLcy, TaxAmountLcy, GrossAmountLcy, "
            "FxRate, GrossAmount, [Status], [Source], ExtractionConfidence, ProcessingSeconds, AiCostUsd, CreatedAtUtc, ExtractionJson) "
            "OUTPUT INSERTED.InvoiceId VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, N'Draft', N'Seed', ?, ?, ?, ?, ?)",
            number_text,
            vendor["id"],
            invoice_date,
            invoice_date + dt.timedelta(days=30),
            vendor["currency"],
            net_lcy,
            tax_lcy,
            gross_lcy,
            fx,
            gross_eur,
            Decimal(rng.randint(82, 99)) / 100,
            Decimal(rng.randint(300, 1400)) / 100,
            Decimal(rng.randint(4000, 30000)) / 1000000,
            created_at,
            json.dumps(extraction),
        )
        for line in lines:
            key, department = accounts[line["final"]]
            reason = (
                f"Vendor default account {line['ai']}"
                if not line["changed"]
                else f"Proposed {line['ai']} from the description; the user chose {line['final']}"
            )
            cursor.execute(
                "INSERT INTO [ap].[InvoiceLine] (InvoiceId, LineNumber, [Description], Quantity, UnitPriceLcy, NetAmount, TaxRate, AccountKey, "
                "DepartmentKey, RegionKey, CodingConfidence, CodingReason, CodingChangedByUser, AiAccountCode) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                invoice_id,
                line["number"],
                f"{DESCRIPTION[line['ai']]} ({vendor['name']})",
                line["qty"],
                line["unit"],
                line["net_eur"],
                tax_rate,
                key,
                department,
                line["region"],
                line["confidence"],
                reason,
                line["changed"],
                line["ai"],
            )
        cursor.execute(
            "EXEC [ap].[usp_PostInvoice] @InvoiceId = ?, @SessionId = NULL, @PostingDate = ?", invoice_id, posting_date
        )
        cursor.fetchall()
        posted.append((invoice_id, posting_date))
        conn.commit()
    for index, reason in zip(REVERSAL_INDEXES, REVERSAL_REASONS, strict=True):
        invoice_id, posting_date = posted[index]
        reversal_date = posting_date + dt.timedelta(days=3 + index % 5)
        cursor.execute(
            "EXEC [ap].[usp_ReverseInvoice] @InvoiceId = ?, @SessionId = NULL, @Reason = ?, @PostingDate = ?",
            invoice_id,
            reason,
            reversal_date,
        )
        cursor.fetchall()
        conn.commit()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load the sample versions, vendors and invoices")
    parser.add_argument("--reload", action="store_true", help="remove the sample rows first")
    parser.add_argument("--refresh-naive", action="store_true",
                        help="only rewrite the Naive step values of the seed versions (keys and everything else stay)")
    args = parser.parse_args(argv)
    try:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass
    conn = migrate.connect()
    try:
        cursor = conn.cursor()
        if args.refresh_naive:
            print(f"Naive step values rewritten: {refresh_naive(conn)}")
            return 0
        if sample_rows_exist(cursor):
            if not args.reload:
                print("Sample rows already exist. Use --reload to replace them.", file=sys.stderr)
                return 1
            remove_samples(cursor)
            conn.commit()
        as_of, seed = read_as_of(cursor)
        conn.commit()
        print(f"plan.Setting: {load_settings(conn)} keys")
        versions = load_versions(conn, as_of)
        print(f"official versions published: {len(versions)}")
        vendors = load_vendors(conn)
        load_invoices(conn, vendors, as_of, seed)
        print(f"vendors: {len(vendors)}, invoices: 40 (2 reversed)")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
