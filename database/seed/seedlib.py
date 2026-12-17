"""Shared helpers for the seed files: deterministic compressed CSV, manifests and type conversion.

A seed directory holds one ``<Table>.csv.gz`` per table and a ``manifest.json``. The manifest records, for each
table: column names and SQL types, row count, SHA-256 of the file, and the exact total of every decimal column.
Everything here is standard library only, so the file-based tests run in CI without a database.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import io
import json
from decimal import Decimal
from pathlib import Path

SEED_DIR = Path(__file__).resolve().parent
LEGACY_DIR = SEED_DIR / "legacy"
DERIVED_DIR = SEED_DIR / "derived"

# Load order = foreign-key order (parents first). Primary keys give a stable row order in the files.
LEGACY_TABLES = {
    "Date": ["DateKey"],
    "Scenario": ["ScenarioKey"],
    "Department": ["DepartmentKey"],
    "Account": ["AccountKey"],
    "Region": ["RegionKey"],
    "Product": ["ProductKey"],
    "CustomerSegment": ["SegmentKey"],
    "ProfitAndLossLine": ["LineKey"],
    "SyntheticDataNotice": ["NoticeKey"],
    "Financials": ["DateKey", "ScenarioKey", "AccountKey", "RegionKey", "ProductKey", "SegmentKey"],
    "RecurringRevenue": ["DateKey", "ScenarioKey", "RegionKey", "ProductKey", "SegmentKey"],
    "Headcount": ["DateKey", "ScenarioKey", "DepartmentKey"],
    "CashFlow": ["DateKey", "ScenarioKey"],
}
DERIVED_TABLES = {
    "Capex": ["DateKey", "ScenarioKey", "CapexCategory"],
    "WorkingCapital": ["DateKey", "ScenarioKey"],
    "Pipeline": ["DateKey", "RegionKey"],
    "PipelineDeal": ["DealKey"],
    "FxRate": ["DateKey", "Currency"],
}
LOAD_ORDER = [(LEGACY_DIR, t) for t in LEGACY_TABLES] + [(DERIVED_DIR, t) for t in DERIVED_TABLES]


# ----------------------------------------------------------------------------- files
def write_table(directory: Path, table: str, columns: list[tuple[str, str]], rows: list[list[str]]) -> dict:
    """Write rows (already strings) as a deterministic .csv.gz and return the manifest entry."""
    directory.mkdir(parents=True, exist_ok=True)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([name for name, _ in columns])
    writer.writerows(rows)
    raw = buffer.getvalue().encode("utf-8")
    path = directory / f"{table}.csv.gz"
    # mtime=0 and an empty name in the header make the bytes identical on every run.
    with path.open("wb") as handle, gzip.GzipFile(filename="", mode="wb", fileobj=handle, mtime=0,
                                                  compresslevel=9) as gz:
        gz.write(raw)
    return manifest_entry(path, columns, rows)


def read_table(directory: Path, table: str) -> tuple[list[str], list[list[str]]]:
    with gzip.open(directory / f"{table}.csv.gz", "rt", encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        return header, [row for row in reader]


def read_dicts(directory: Path, table: str) -> list[dict[str, str]]:
    header, rows = read_table(directory, table)
    return [dict(zip(header, row, strict=True)) for row in rows]


def manifest_entry(path: Path, columns: list[tuple[str, str]], rows: list[list[str]]) -> dict:
    sums = {}
    for index, (name, sql_type) in enumerate(columns):
        if sql_type.startswith("decimal"):
            sums[name] = str(sum((Decimal(r[index]) for r in rows), Decimal(0)))
    return {
        "columns": [[name, sql_type] for name, sql_type in columns],
        "rows": len(rows),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "decimal_sums": sums,
    }


def write_manifest(directory: Path, entries: dict[str, dict], note: str) -> None:
    manifest = {"note": note, "tables": dict(sorted(entries.items()))}
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def read_manifest(directory: Path) -> dict:
    return json.loads((directory / "manifest.json").read_text(encoding="utf-8"))


def verify_directory(directory: Path) -> list[str]:
    """Return a list of problems (empty = the files match the manifest exactly)."""
    problems: list[str] = []
    manifest = read_manifest(directory)
    on_disk = {p.name[: -len(".csv.gz")] for p in directory.glob("*.csv.gz")}
    if on_disk != set(manifest["tables"]):
        problems.append(f"{directory.name}: files {sorted(on_disk)} differ from manifest {sorted(manifest['tables'])}")
    for table, entry in manifest["tables"].items():
        path = directory / f"{table}.csv.gz"
        if not path.exists():
            continue
        columns = [(name, sql_type) for name, sql_type in entry["columns"]]
        header, rows = read_table(directory, table)
        if header != [name for name, _ in columns]:
            problems.append(f"{table}: header differs from manifest")
            continue
        actual = manifest_entry(path, columns, rows)
        for key in ("rows", "sha256", "decimal_sums"):
            if actual[key] != entry[key]:
                problems.append(f"{table}: {key} differs from manifest")
    return problems


# ------------------------------------------------------------------------ type handling
def to_python(sql_type: str, text: str):
    """Convert a CSV string to the Python value the loader sends to SQL Server."""
    if sql_type == "int":
        return int(text)
    if sql_type.startswith("decimal"):
        return Decimal(text)
    if sql_type == "date":
        return dt.date.fromisoformat(text)
    if sql_type == "bit":
        return int(text)
    return text


def sql_type_name(data_type: str, precision, scale) -> str:
    """Map an INFORMATION_SCHEMA type to the short type names used in manifests."""
    data_type = data_type.lower()
    if data_type in ("int", "smallint", "bigint", "tinyint"):
        return "int"
    if data_type in ("decimal", "numeric"):
        return f"decimal({precision},{scale})"
    if data_type == "date":
        return "date"
    if data_type == "bit":
        return "bit"
    if data_type in ("nvarchar", "varchar", "nchar", "char"):
        return "str"
    raise ValueError(f"unsupported SQL type for seed files: {data_type}")


def to_text(value) -> str:
    """Convert a value read from SQL Server to its exact CSV text."""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    return str(value)


def month_end_key(year: int, month: int) -> int:
    """DateKey (yyyymmdd) of the last day of a month."""
    first_next = dt.date(year + (month == 12), month % 12 + 1, 1)
    last = first_next - dt.timedelta(days=1)
    return last.year * 10000 + last.month * 100 + last.day


def add_months(year: int, month: int, n: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + n
    return index // 12, index % 12 + 1
