"""Build a database in the SEED STATE: migrations + seed files + sample data, and no roll-forward.

Usage (from the ``database`` folder)::

    python tools/build_seed_db.py --name FinanceHub_seed            # create it, or confirm it is in the seed state
    python tools/build_seed_db.py --name FinanceHub_seed --rebuild  # drop it and build it again
    python tools/build_seed_db.py --name FinanceHub_seed --no-samples

Why it exists: the working database ``FinanceHub`` is rolled forward by the monthly job and no longer equals the legacy data.
Tests that need the exact legacy state (DB-03, the covenant headroom, the sample counts) and the Power BI regression of
milestone 2.1 (legacy report against ``FinanceHub_seed``) use this database. The roll-forward tests build a throw-away
database ``FinanceHub_roll`` with the same code.

The server and the login come from FINANCEHUB_CONN; only the database name is replaced. The tool never touches
``FinanceHub`` or ``FinanceAnalytics``: it refuses those two names.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "seed"))
import load_samples  # noqa: E402
import load_seed  # noqa: E402
import migrate  # noqa: E402
import seedlib  # noqa: E402

PROTECTED = {"financehub", "financeanalytics", "master", "model", "msdb", "tempdb"}


def is_azure(conn_string: str | None) -> bool:
    """True when a connection string points at Azure SQL (every database there is billed, so tools must not create any)."""
    return bool(conn_string) and ".database.windows.net" in conn_string.lower()


def conn_string_for(database: str, base: str | None = None) -> str:
    """FINANCEHUB_CONN with its Database=... replaced."""
    base = base or os.environ.get("FINANCEHUB_CONN")
    if not base:
        raise RuntimeError("FINANCEHUB_CONN is not set. Copy database/.env.example to database/.env.")
    if is_azure(base):
        # Every connection string this tool uses comes through here, so this one check covers create, drop and exists.
        raise ValueError("Refusing to create, drop or build databases on Azure SQL (each one is billed). Use a local SQL Server.")
    if re.search(r"(?i)\bDatabase=[^;]*", base):
        return re.sub(r"(?i)\bDatabase=[^;]*", f"Database={database}", base)
    return base.rstrip(";") + f";Database={database}"


def check_name(name: str) -> None:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
        raise ValueError(f"Bad database name: {name}")
    if name.lower() in PROTECTED:
        raise ValueError(f"Refusing to build into {name}: it is the working database, the owner's backup or a system database")


def database_exists(name: str) -> bool:
    import pyodbc

    conn = pyodbc.connect(conn_string_for("master"), autocommit=True)
    try:
        return conn.cursor().execute("SELECT COUNT(*) FROM sys.databases WHERE name = ?", name).fetchone()[0] == 1
    finally:
        conn.close()


def drop_database(name: str) -> None:
    check_name(name)
    import pyodbc

    conn = pyodbc.connect(conn_string_for("master"), autocommit=True)
    try:
        cursor = conn.cursor()
        if cursor.execute("SELECT COUNT(*) FROM sys.databases WHERE name = ?", name).fetchone()[0]:
            cursor.execute(f"ALTER DATABASE [{name}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE")
            cursor.execute(f"DROP DATABASE [{name}]")
    finally:
        conn.close()


def create_database(name: str) -> None:
    check_name(name)
    import pyodbc

    conn = pyodbc.connect(conn_string_for("master"), autocommit=True)
    try:
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE [{name}]")
        cursor.execute(f"ALTER DATABASE [{name}] SET COMPATIBILITY_LEVEL = 160")
    finally:
        conn.close()


def seed_as_of_text() -> str:
    """The as-of date of the seed files (ISO text)."""
    return seedlib.read_dicts(seedlib.LEGACY_DIR, "SyntheticDataNotice")[0]["ActualsThrough"]


def is_seed_state(name: str) -> bool:
    """True when the database has every migration, the seed as-of and no rolled month."""
    import pyodbc

    try:
        conn = pyodbc.connect(conn_string_for(name), autocommit=False)
    except pyodbc.Error:
        return False
    try:
        applied = migrate.applied_versions(conn)
        if set(applied) != {m.version for m in migrate.discover()}:
            return False
        cursor = conn.cursor()
        as_of = cursor.execute("SELECT ActualsThrough FROM demo.SyntheticDataNotice").fetchone()
        return bool(as_of) and as_of[0].isoformat() == seed_as_of_text()
    except pyodbc.Error:
        return False
    finally:
        conn.close()


def build(name: str, samples: bool = True) -> None:
    """Create the database and fill it. The environment variable FINANCEHUB_CONN is pointed at it for the loaders."""
    check_name(name)
    create_database(name)
    previous = os.environ.get("FINANCEHUB_CONN")
    os.environ["FINANCEHUB_CONN"] = conn_string_for(name, previous)
    try:
        conn = migrate.connect()
        try:
            migrate.apply_pending(conn, migrate.discover())
        finally:
            conn.close()
        if load_seed.main([]) != 0:
            raise RuntimeError("load_seed.py failed")
        if samples and load_samples.main([]) != 0:
            raise RuntimeError("load_samples.py failed")
    finally:
        if previous is None:
            os.environ.pop("FINANCEHUB_CONN", None)
        else:
            os.environ["FINANCEHUB_CONN"] = previous


def ensure(name: str, rebuild: bool = False, samples: bool = True) -> str:
    """Make sure the database exists in the seed state. Returns its connection string."""
    check_name(name)
    if rebuild:
        drop_database(name)
    elif database_exists(name):
        if is_seed_state(name):
            return conn_string_for(name)
        raise RuntimeError(f"{name} exists but is not in the seed state. Run build_seed_db.py --name {name} --rebuild")
    build(name, samples)
    return conn_string_for(name)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--name", default="FinanceHub_seed", help="database name (default FinanceHub_seed)")
    parser.add_argument("--rebuild", action="store_true", help="drop the database first")
    parser.add_argument("--no-samples", action="store_true", help="skip the sample versions, vendors and invoices")
    args = parser.parse_args(argv)
    with contextlib.suppress(ImportError):
        from dotenv import load_dotenv

        load_dotenv(HERE.parent / ".env")
    existed = database_exists(args.name) and not args.rebuild
    ensure(args.name, rebuild=args.rebuild, samples=not args.no_samples)
    print(f"{args.name}: {'already in the seed state' if existed else 'built in the seed state'} (as-of {seed_as_of_text()})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
