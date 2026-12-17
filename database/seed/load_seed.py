"""Load the seed files (database/seed/legacy and database/seed/derived) into FinanceHub.demo.

Usage (from the ``database`` folder, after ``python tools/migrate.py``)::

    python seed/load_seed.py             # load into empty tables
    python seed/load_seed.py --reload    # empty the seed tables first, then load again

The same script works on local SQL Server, in CI and on Azure SQL: it needs only FINANCEHUB_CONN, plain INSERTs
and no access to the original database. Files are checked against their manifest before anything is inserted.
Each table is loaded in its own transaction.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import seedlib

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import migrate  # noqa: E402  (shares the connection code with the migration tool)


def table_counts(cursor) -> dict[str, int]:
    counts = {}
    for _, table in seedlib.LOAD_ORDER:
        cursor.execute(f"SELECT COUNT(*) FROM [demo].[{table}]")
        counts[table] = cursor.fetchone()[0]
    return counts


def seed_as_of_key() -> int:
    """The as-of month-end of the seed files, as a DateKey."""
    text = seedlib.read_dicts(seedlib.LEGACY_DIR, "SyntheticDataNotice")[0]["ActualsThrough"]
    return int(text.replace("-", ""))


def months_after_seed(cursor) -> list[int]:
    """Actual months in the database after the seed files' as-of month (added by the roll-forward job), as DateKeys."""
    cursor.execute(
        "SELECT DISTINCT c.DateKey FROM [demo].[CashFlow] c JOIN [demo].[Scenario] s ON s.ScenarioKey = c.ScenarioKey "
        "AND s.ScenarioType = N'Actual' WHERE c.DateKey > ? ORDER BY c.DateKey",
        seed_as_of_key(),
    )
    months = [row[0] for row in cursor.fetchall()]
    cursor.execute("SELECT ActualsThrough FROM [demo].[SyntheticDataNotice]")
    row = cursor.fetchone()
    if row and int(row[0].isoformat().replace("-", "")) > seed_as_of_key():
        months.append(int(row[0].isoformat().replace("-", "")))
    return sorted(set(months))


def input_size(sql_type: str):
    """Tell pyodbc the exact parameter type so fast_executemany never guesses from the first row."""
    import pyodbc

    if sql_type == "int":
        return (pyodbc.SQL_INTEGER, 0, 0)
    if sql_type.startswith("decimal"):
        precision, scale = (int(x) for x in sql_type[len("decimal("):-1].split(","))
        return (pyodbc.SQL_DECIMAL, precision, scale)
    if sql_type == "date":
        return (pyodbc.SQL_TYPE_DATE, 0, 0)
    if sql_type == "bit":
        return (pyodbc.SQL_BIT, 0, 0)
    return (pyodbc.SQL_WVARCHAR, 4000, 0)


def load_table(conn, directory: Path, table: str, entry: dict) -> int:
    columns = entry["columns"]
    header, rows = seedlib.read_table(directory, table)
    assert header == [name for name, _ in columns]
    converted = [[seedlib.to_python(sql_type, text) for (_, sql_type), text in zip(columns, row, strict=True)]
                 for row in rows]
    names = ", ".join(f"[{name}]" for name, _ in columns)
    marks = ", ".join("?" for _ in columns)
    cursor = conn.cursor()
    try:
        cursor.fast_executemany = True
        cursor.setinputsizes([input_size(sql_type) for _, sql_type in columns])
        cursor.executemany(f"INSERT INTO [demo].[{table}] ({names}) VALUES ({marks})", converted)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return len(converted)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load the seed files into FinanceHub.demo")
    parser.add_argument("--reload", action="store_true", help="empty the seed tables first")
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass

    problems = [p for d in (seedlib.LEGACY_DIR, seedlib.DERIVED_DIR) for p in seedlib.verify_directory(d)]
    if problems:
        print("Seed files do not match their manifest; nothing was loaded:", *problems, sep="\n  ", file=sys.stderr)
        return 1

    conn = migrate.connect()
    try:
        counts = table_counts(conn.cursor())
        conn.commit()
        if any(counts.values()) and not args.reload:
            filled = [t for t, n in counts.items() if n]
            print(f"Tables already contain rows ({', '.join(filled)}). Use --reload to replace them.",
                  file=sys.stderr)
            return 1
        if args.reload:
            later = months_after_seed(conn.cursor())
            conn.commit()
            if later:
                print("Refusing to reload: --reload empties the demo tables and would delete the months the roll-forward "
                      f"job added after the seed as-of month ({seed_as_of_key()}): {', '.join(str(m) for m in later)}. "
                      "Nothing was changed. To get the seed state again, build a separate database with "
                      "tools/build_seed_db.py.", file=sys.stderr)
                return 1
            cursor = conn.cursor()
            try:
                for _, table in reversed(seedlib.LOAD_ORDER):  # children before parents
                    cursor.execute(f"DELETE FROM [demo].[{table}]")
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        manifests = {d: seedlib.read_manifest(d)["tables"] for d in (seedlib.LEGACY_DIR, seedlib.DERIVED_DIR)}
        for directory, table in seedlib.LOAD_ORDER:
            n = load_table(conn, directory, table, manifests[directory][table])
            print(f"loaded {table:22} {n:>7} rows")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
