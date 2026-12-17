"""The throw-away database of the end-to-end test: migrations, seed data, sample versions, then the monthly roll to a fixed month.

    python apps/forecast-studio/e2e/build_db.py

FINANCEHUB_CONN says which SQL Server; the database name in it is replaced by FinanceHub_e2e, which is dropped and built again.
It refuses Azure SQL (database/tools/build_seed_db.py). FinanceHub and FinanceAnalytics are never touched.
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for folder in ("tools", "seed", "jobs"):
    sys.path.insert(0, str(ROOT / "database" / folder))
import build_seed_db  # noqa: E402

NAME = "FinanceHub_e2e"
AS_OF = dt.date(2026, 11, 30)  # fixed, so the test sees the same months whenever it runs: forecast Dec 26 to Nov 27


def build() -> str:
    """Returns the connection string of the new database."""
    import migrate  # noqa: PLC0415
    import rollforward  # noqa: PLC0415  (needs pyodbc)

    conn_string = build_seed_db.ensure(NAME, rebuild=True)
    conn = migrate.connect(conn_string)
    try:
        result = rollforward.run(conn, target=AS_OF)
    finally:
        conn.close()
    if result["as_of_after"] != AS_OF.isoformat():
        raise RuntimeError(f"the roll stopped at {result['as_of_after']}, expected {AS_OF}")
    return conn_string


if __name__ == "__main__":
    build()
    print(f"{NAME}: built, actual months through {AS_OF}")
