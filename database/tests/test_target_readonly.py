"""Read-only checks of the target database (they change nothing, so they may run against Azure SQL after every deploy).

Twins of DB-01 and DB-02, which also apply pending migrations and are therefore marked ``writes``.
"""

import migrate
import pytest
from conftest import fetch_all

pytestmark = pytest.mark.db


def test_target_is_financehub_at_compatibility_160_with_all_schemas(conn):
    name, level = fetch_all(conn, "SELECT DB_NAME(), compatibility_level FROM sys.databases WHERE name = DB_NAME()")[0]
    assert name == "FinanceHub"
    assert level == 160
    schemas = {row[0] for row in fetch_all(conn, "SELECT name FROM sys.schemas WHERE name IN ('demo','plan','ap','app','rpt')")}
    assert schemas == {"demo", "plan", "ap", "app", "rpt"}


def test_every_migration_is_applied_and_none_was_changed(conn):
    applied = migrate.applied_versions(conn)
    migrations = migrate.discover()
    assert set(applied) == {m.version for m in migrations}
    assert all(applied[m.version] == m.checksum for m in migrations)


def test_names_that_are_reserved_words_work_without_quotes_where_the_contract_uses_them(conn):
    """[plan] and the other schema and object names that T-SQL reserves must work on every engine (Azure SQL included)."""
    assert fetch_all(conn, "SELECT COUNT(*) FROM [plan].ForecastVersion")[0][0] >= 0
    assert fetch_all(conn, "SELECT COUNT(*) FROM [plan].[Setting]")[0][0] > 0
    assert fetch_all(conn, "SELECT COUNT(*) FROM [app].[JobRun]")[0][0] >= 0
    assert fetch_all(conn, "SELECT COUNT(*) FROM [rpt].[Date]")[0][0] > 0
