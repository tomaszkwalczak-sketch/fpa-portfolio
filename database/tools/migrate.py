"""Apply numbered SQL migrations to the FinanceHub database.

Usage (from the ``database`` folder)::

    python tools/migrate.py            # apply everything that is not applied yet
    python tools/migrate.py --status   # show applied / pending, change nothing

Rules:
* Files are ``migrations/V###__description.sql`` and are applied in number order.
* Each file is split on lines that contain only ``GO`` and run as one transaction.
* Applied files are recorded in ``dbo.SchemaVersion`` with a SHA-256 checksum.
  A second run does nothing. If an applied file was edited, the tool stops with an error
  (an applied migration must never change; add a new one instead).
* The connection comes from the environment variable ``FINANCEHUB_CONN`` (see ``.env.example``).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"
FILE_PATTERN = re.compile(r"^V(\d{3})__([A-Za-z0-9_]+)\.sql$")
GO_PATTERN = re.compile(r"^\s*GO\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    path: Path
    checksum: str


def split_batches(script: str) -> list[str]:
    """Split a T-SQL script on lines that contain only GO. Empty batches are dropped."""
    batches: list[str] = []
    current: list[str] = []
    for line in script.splitlines():
        if GO_PATTERN.match(line):
            batches.append("\n".join(current))
            current = []
        else:
            current.append(line)
    batches.append("\n".join(current))
    return [b.strip() for b in batches if b.strip()]


def checksum_of(text: str) -> str:
    # Normalise line endings so Windows and Linux checkouts give the same checksum.
    normalised = text.replace("\r\n", "\n").encode("utf-8")
    return hashlib.sha256(normalised).hexdigest()


def discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """Return the migration files in version order. Fails on bad names or duplicate numbers."""
    found: list[Migration] = []
    for path in sorted(directory.glob("*.sql")):
        match = FILE_PATTERN.match(path.name)
        if not match:
            raise ValueError(f"Bad migration file name: {path.name} (expected V###__name.sql)")
        text = path.read_text(encoding="utf-8-sig")
        found.append(Migration(int(match.group(1)), match.group(2), path, checksum_of(text)))
    found.sort(key=lambda m: m.version)
    versions = [m.version for m in found]
    if len(versions) != len(set(versions)):
        raise ValueError("Two migration files share the same version number")
    return found


def connect(conn_str: str | None = None):
    import azure_auth  # noqa: F401  (installs "Authentication=AzureCliToken" for Azure SQL; plain strings are untouched)
    import pyodbc  # imported here so the pure functions above work without a driver

    conn_str = conn_str or os.environ.get("FINANCEHUB_CONN")
    if not conn_str:
        raise RuntimeError("FINANCEHUB_CONN is not set. Copy database/.env.example to database/.env.")
    return pyodbc.connect(conn_str, autocommit=False)


def applied_versions(conn) -> dict[int, str]:
    """Return {version: checksum} from dbo.SchemaVersion (empty if the table does not exist yet)."""
    cur = conn.cursor()
    cur.execute("SELECT OBJECT_ID(N'dbo.SchemaVersion', N'U')")
    if cur.fetchone()[0] is None:
        return {}
    cur.execute("SELECT Version, Checksum FROM dbo.SchemaVersion")
    return {int(row[0]): row[1] for row in cur.fetchall()}


def apply_pending(conn, migrations: list[Migration]) -> list[Migration]:
    """Apply every migration not yet recorded. Returns the ones applied in this run."""
    applied = applied_versions(conn)
    conn.commit()
    for m in migrations:
        if m.version in applied and applied[m.version] != m.checksum:
            raise RuntimeError(
                f"{m.path.name} was changed after it was applied. "
                "Never edit an applied migration; add a new one."
            )
    done: list[Migration] = []
    for m in migrations:
        if m.version in applied:
            continue
        cur = conn.cursor()
        try:
            for batch in split_batches(m.path.read_text(encoding="utf-8-sig")):
                cur.execute(batch)
            cur.execute(
                "INSERT INTO dbo.SchemaVersion (Version, Name, Checksum) VALUES (?, ?, ?)",
                m.version,
                m.name,
                m.checksum,
            )
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        done.append(m)
    return done


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--status", action="store_true", help="show applied/pending, change nothing")
    args = parser.parse_args(argv)

    try:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass

    migrations = discover()
    conn = connect()
    try:
        if args.status:
            applied = applied_versions(conn)
            for m in migrations:
                print(f"{'applied' if m.version in applied else 'pending':8} {m.path.name}")
            return 0
        done = apply_pending(conn, migrations)
    finally:
        conn.close()

    if done:
        for m in done:
            print(f"applied  {m.path.name}")
    else:
        print("Nothing to apply: database is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
