"""DB-01 and DB-02: need the local FinanceHub database (skipped without FINANCEHUB_CONN)."""

import migrate
import pytest
from conftest import fetch_all

pytestmark = pytest.mark.db


@pytest.mark.writes  # applies pending migrations; the read-only twin is test_target_readonly.py
def test_db01_database_and_schemas(conn):
    migrate.apply_pending(conn, migrate.discover())
    cur = conn.cursor()
    cur.execute("SELECT DB_NAME(), compatibility_level FROM sys.databases WHERE name = DB_NAME()")
    name, level = cur.fetchone()
    assert name == "FinanceHub"
    assert level == 160
    cur.execute("SELECT name FROM sys.schemas WHERE name IN ('demo','plan','ap','app','rpt')")
    assert {row[0] for row in cur.fetchall()} == {"demo", "plan", "ap", "app", "rpt"}


@pytest.mark.writes  # applies pending migrations; the read-only twin is test_target_readonly.py
def test_db02_migrations_recorded_and_second_run_is_a_noop(conn):
    migrations = migrate.discover()
    migrate.apply_pending(conn, migrations)  # first run (may already be applied)
    assert migrate.apply_pending(conn, migrations) == []  # second run changes nothing
    applied = migrate.applied_versions(conn)
    assert set(applied) == {m.version for m in migrations}
    assert all(applied[m.version] == m.checksum for m in migrations)


def test_the_test_connection_fails_fast_on_a_lock_wait():
    """Step 0c: connections use SET LOCK_TIMEOUT 30000; a blocked statement fails with error 1222 instead of hanging."""
    import pyodbc
    from conftest import _connect

    holder, waiter = _connect("FINANCEHUB_CONN"), _connect("FINANCEHUB_CONN")
    try:
        assert fetch_all(waiter, "SELECT @@LOCK_TIMEOUT")[0][0] == 30000
        holder.cursor().execute("CREATE TABLE ##lock_probe (Id INT)")
        holder.cursor().execute("INSERT INTO ##lock_probe VALUES (1)")  # holder keeps an exclusive lock (open transaction)
        waiter.cursor().execute("SET LOCK_TIMEOUT 500")  # shorter, only to keep the test quick
        with pytest.raises(pyodbc.Error) as error:
            waiter.cursor().execute("SELECT COUNT(*) FROM ##lock_probe").fetchall()
        assert "1222" in str(error.value)
    finally:
        holder.rollback()
        waiter.rollback()
        holder.close()
        waiter.close()
