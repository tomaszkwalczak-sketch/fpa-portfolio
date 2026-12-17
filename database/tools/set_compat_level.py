"""Set the compatibility level of the connected database to 160 (idempotent).

Usage (from the ``database`` folder)::

    python tools/set_compat_level.py

Azure SQL cannot set the compatibility level in Bicep, and ALTER DATABASE cannot run inside a migration (migrations run in
a transaction). So this small tool does it: it changes nothing when the level is already right. Local SQL Server is already
at 160 (README). The read-only test ``test_target_readonly.py`` checks the result. The connection comes from FINANCEHUB_CONN.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

LEVEL = 160


def main() -> int:
    try:
        from dotenv import load_dotenv

        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    except ImportError:
        pass
    import pyodbc

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import azure_auth  # noqa: F401

    conn = pyodbc.connect(os.environ["FINANCEHUB_CONN"], autocommit=True)
    cursor = conn.cursor()
    name, level = cursor.execute("SELECT DB_NAME(), compatibility_level FROM sys.databases WHERE name = DB_NAME()").fetchone()
    if level == LEVEL:
        print(f"{name}: compatibility level is already {LEVEL}.")
        return 0
    cursor.execute(f"ALTER DATABASE CURRENT SET COMPATIBILITY_LEVEL = {LEVEL}")
    print(f"{name}: compatibility level changed from {level} to {LEVEL}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
