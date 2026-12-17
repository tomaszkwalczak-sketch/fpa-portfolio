"""Database connection. Password-free sign-in lives in database/tools/azure_auth.py (one copy for the whole project):
Trusted_Connection locally, Authentication=AzureCliToken on the owner's PC, Authentication=ManagedIdentityToken in Azure.

A small pool keeps a few connections open, because opening one (token, TLS, login) costs more than a typical request.
"""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

from . import settings

sys.path.insert(0, str(settings.REPO_ROOT / "database" / "tools"))
import azure_auth  # noqa: E402,F401  (importing it installs the sign-in wrapper around pyodbc.connect)
import pyodbc  # noqa: E402

POOL_SIZE = 4  # idle connections kept
MAX_AGE_SECONDS = 600  # a connection is replaced after 10 minutes (managed-identity tokens expire, Azure drops idle sessions)

_pool: list[tuple[pyodbc.Connection, float]] = []
_lock = threading.Lock()


def connect() -> pyodbc.Connection:
    """A new connection. Every connection waits for a lock at most 30 seconds (docs/DEPLOYMENT.md, section 5)."""
    conn = pyodbc.connect(settings.connection_string(), timeout=60)
    conn.cursor().execute("SET LOCK_TIMEOUT 30000")
    return conn


def _take() -> tuple[pyodbc.Connection, float] | None:
    now = time.monotonic()
    while True:
        with _lock:
            if not _pool:
                return None
            conn, born = _pool.pop()
        if now - born < MAX_AGE_SECONDS:
            return conn, born
        _close(conn)


def _close(conn: pyodbc.Connection) -> None:
    try:
        conn.close()
    except Exception:  # noqa: BLE001  (closing a broken connection must never raise)
        pass


@contextmanager
def connection() -> Iterator[pyodbc.Connection]:
    """A pooled connection. Commits on success; after an error the connection is thrown away, never reused."""
    taken = _take()
    conn, born = taken if taken else (connect(), time.monotonic())
    try:
        yield conn
        conn.commit()
    except BaseException:
        _close(conn)
        raise
    with _lock:
        if len(_pool) < POOL_SIZE:
            _pool.append((conn, born))
            return
    _close(conn)


def close_pool() -> None:
    with _lock:
        items, _pool[:] = list(_pool), []
    for conn, _ in items:
        _close(conn)
