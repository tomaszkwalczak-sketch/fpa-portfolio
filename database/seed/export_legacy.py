"""One-off export of FinanceAnalytics.demo to compressed CSV seed files (READ-ONLY).

Run by hand, never in CI::

    python seed/export_legacy.py

The connection comes from FINANCEANALYTICS_CONN (see database/.env.example). Only SELECT statements are sent;
nothing in FinanceAnalytics is changed. Output: database/seed/legacy/<Table>.csv.gz and manifest.json.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import seedlib


def read_only(cursor, sql: str, *params):
    """Execute a statement only if it is a SELECT: this script must never write."""
    if not sql.lstrip().upper().startswith("SELECT"):
        raise RuntimeError("export_legacy.py may only run SELECT statements")
    return cursor.execute(sql, *params)


def main() -> int:
    import pyodbc

    try:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass
    conn_str = os.environ.get("FINANCEANALYTICS_CONN")
    if not conn_str:
        print("FINANCEANALYTICS_CONN is not set (see database/.env.example)", file=sys.stderr)
        return 1

    conn = pyodbc.connect(conn_str, autocommit=True)
    cursor = conn.cursor()
    entries = {}
    for table, pk in seedlib.LEGACY_TABLES.items():
        read_only(
            cursor,
            "SELECT COLUMN_NAME, DATA_TYPE, NUMERIC_PRECISION, NUMERIC_SCALE FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = 'demo' AND TABLE_NAME = ? ORDER BY ORDINAL_POSITION",
            table,
        )
        columns = [(name, seedlib.sql_type_name(dtype, prec, scale)) for name, dtype, prec, scale in cursor.fetchall()]
        order = ", ".join(f"[{c}]" for c in pk)
        select_list = ", ".join(f"[{name}]" for name, _ in columns)
        read_only(cursor, f"SELECT {select_list} FROM [demo].[{table}] ORDER BY {order}")
        rows = [[seedlib.to_text(v) for v in row] for row in cursor.fetchall()]
        entries[table] = seedlib.write_table(seedlib.LEGACY_DIR, table, columns, rows)
        print(f"{table:22} {len(rows):>7} rows")
    conn.close()
    seedlib.write_manifest(
        seedlib.LEGACY_DIR,
        entries,
        "Copied once from FinanceAnalytics.demo (synthetic data, fictional company). Do not edit by hand.",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
