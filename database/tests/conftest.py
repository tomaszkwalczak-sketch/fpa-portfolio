import contextlib
import os
import uuid
from pathlib import Path

import pytest

try:
    import azure_auth  # noqa: F401  (tools/: lets "Authentication=AzureCliToken" work for Azure SQL)
except ImportError:  # no pyodbc on a plain CI runner: the db tests are skipped there anyway
    pass

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass


# --------------------------------------------------------------------------------------------------- where a test may run
# Two markers are added automatically from the fixtures a test uses (docs/DEPLOYMENT.md, "Tests against Azure"):
#   local_only  creates scratch databases or needs the seed-state / legacy database. Never runs against Azure SQL
#               (every database there is billed), so it is skipped there.
#   writes      writes TEST rows (and removes them again) or attempts DML as a restricted user. Skipped against Azure SQL unless
#               ALLOW_AZURE_WRITE_TESTS=1, so a deploy workflow can never write into the database behind the public site.
#               Run them by hand when needed. A test that only creates and drops a temporary user to PROBE rights
#               (HAS_PERMS_BY_NAME) carries @pytest.mark.readonly, which overrides the automatic "writes".
# The read-only run against Azure is:  pytest -m "db and not writes and not local_only"
LOCAL_ONLY_FIXTURES = {"seed_conn", "seed_conn_string", "legacy_conn", "rolled", "roll_conn", "clean_db", "jobs_db", "db"}
WRITE_FIXTURES = {"scratch", "role_user"}


def on_azure() -> bool:
    return ".database.windows.net" in os.environ.get("FINANCEHUB_CONN", "").lower()


def pytest_collection_modifyitems(items):
    for item in items:
        names = set(getattr(item, "fixturenames", ()))
        if names & LOCAL_ONLY_FIXTURES:
            item.add_marker(pytest.mark.local_only)
        if names & WRITE_FIXTURES and not item.get_closest_marker("readonly"):
            item.add_marker(pytest.mark.writes)
        if not on_azure():
            continue
        if item.get_closest_marker("local_only"):
            item.add_marker(pytest.mark.skip(reason="local only: creates scratch databases or needs the seed-state database (never on Azure SQL)"))
        elif item.get_closest_marker("writes") and os.environ.get("ALLOW_AZURE_WRITE_TESTS") != "1":
            item.add_marker(pytest.mark.skip(reason="writes TEST rows: not run against Azure unless ALLOW_AZURE_WRITE_TESTS=1"))


def _connect(variable: str):
    if not os.environ.get(variable):
        pytest.skip(f"{variable} is not set")
    import pyodbc

    try:
        connection = pyodbc.connect(os.environ[variable], autocommit=False)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot connect with {variable}: {exc}")
    # A lock wait must fail fast with a clear error (1222) instead of hanging a test run: wait at most 30 seconds.
    connection.cursor().execute("SET LOCK_TIMEOUT 30000")
    return connection


@pytest.fixture
def conn():
    """A connection to the local FinanceHub database; the test is skipped if there is none."""
    connection = _connect("FINANCEHUB_CONN")
    yield connection
    connection.close()


def _connect_string(conn_string: str):
    import pyodbc

    try:
        connection = pyodbc.connect(conn_string, autocommit=False)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot connect: {exc}")
    connection.cursor().execute("SET LOCK_TIMEOUT 30000")
    return connection


@pytest.fixture(scope="session")
def seed_conn_string():
    """The seed-state database FinanceHub_seed (migrations + seed files + samples, no roll), built on first use and rebuilt if it
    is stale. Exact comparisons with the legacy data and the covenant headroom use it, because FinanceHub itself is rolled forward."""
    if not os.environ.get("FINANCEHUB_CONN"):
        pytest.skip("FINANCEHUB_CONN is not set")
    import build_seed_db

    try:
        try:
            return build_seed_db.ensure("FinanceHub_seed")
        except RuntimeError:
            return build_seed_db.ensure("FinanceHub_seed", rebuild=True)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot build FinanceHub_seed: {exc}")


@pytest.fixture
def seed_conn(seed_conn_string):
    """A connection to FinanceHub_seed. Tests only read from it."""
    connection = _connect_string(seed_conn_string)
    yield connection
    connection.close()


@pytest.fixture
def legacy_conn():
    """READ-ONLY use: a connection to the original FinanceAnalytics database (the owner's backup)."""
    connection = _connect("FINANCEANALYTICS_CONN")
    yield connection
    connection.close()


@pytest.fixture
def scratch(conn):
    """A connection plus a guarantee that every temporary TEST row is removed before and after the test."""
    import helpers

    helpers.purge(conn)
    yield conn
    helpers.purge(conn)


@pytest.fixture
def role_user(conn):
    """Create a user without login in a role; yields a function that runs code as that user."""
    created = []

    @contextlib.contextmanager
    def as_role(role):
        name = f"t_{role}_{uuid.uuid4().hex[:6]}"
        cursor = conn.cursor()
        cursor.execute(f"CREATE USER [{name}] WITHOUT LOGIN")
        cursor.execute(f"ALTER ROLE [{role}] ADD MEMBER [{name}]")
        conn.commit()
        created.append((role, name))
        cursor.execute(f"EXECUTE AS USER = '{name}'")
        try:
            yield conn.cursor()
        finally:
            with contextlib.suppress(_pyodbc().Error):
                conn.rollback()
            conn.cursor().execute("REVERT")
            conn.commit()

    yield as_role
    cursor = conn.cursor()
    for role, name in created:
        with contextlib.suppress(_pyodbc().Error):
            cursor.execute("REVERT")
        cursor.execute(f"ALTER ROLE [{role}] DROP MEMBER [{name}]")
        cursor.execute(f"DROP USER [{name}]")
    conn.commit()


def _pyodbc():
    import pyodbc

    return pyodbc


def fetch_all(connection, sql, *params):
    """Run a SELECT and return all rows. Tests only ever read."""
    assert sql.lstrip().upper().startswith(("SELECT", "WITH")), "tests may only run SELECT statements"
    cursor = connection.cursor()
    cursor.execute(sql, *params)
    return cursor.fetchall()
