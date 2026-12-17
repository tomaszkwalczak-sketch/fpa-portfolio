"""Anonymous sessions (FORECAST_STUDIO.md section 7, FS-05).

The session token is the session id: a random UUID made here (uuid4, from the operating system's secure random source), stored in
app.Session. Nothing about the person is stored: only the time and a salted hash of the IP address (never the address), which
the rate limits use. The salt is the Turnstile secret plus the UTC date, so hashes cannot be linked across days.
"""

from __future__ import annotations

import hashlib
import hmac
import threading
import time
import uuid
from datetime import UTC, datetime

from fastapi import Request

from . import db, settings
from .errors import ApiError

CACHE_SECONDS = 60  # a session found valid is trusted for a minute without asking the database again
_valid_until: dict[str, float] = {}
_lock = threading.Lock()


def client_ip(request: Request) -> str:
    """The caller's address. The Container Apps ingress appends the real address to X-Forwarded-For, so the LAST entry is the
    one the platform vouches for; the first can be written by the caller."""
    forwarded = request.headers.get("x-forwarded-for", "")
    parts = [p.strip() for p in forwarded.split(",") if p.strip()]
    if parts:
        return parts[-1]
    return request.client.host if request.client else "unknown"


def ip_hash(ip: str, now: datetime | None = None) -> str:
    day = (now or datetime.now(UTC)).strftime("%Y-%m-%d")
    key = f"{settings.turnstile_secret() or 'no-secret'}|{day}".encode()
    return hmac.new(key, ip.encode(), hashlib.sha256).hexdigest()  # 64 hex characters = CHAR(64)


def create(conn, ip_digest: str) -> str:
    session_id = str(uuid.uuid4())
    conn.cursor().execute("INSERT INTO [app].[Session] (SessionId, IpHash, TurnstileOk) VALUES (?, ?, 1)", session_id, ip_digest)
    return session_id


def _unauthorised() -> ApiError:
    return ApiError(401, "session_required", "Your session is missing or has ended. Please reload the page.")


def parse_bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        raise _unauthorised()
    try:
        return str(uuid.UUID(value.strip()))
    except ValueError:
        raise _unauthorised() from None


def require(request: Request) -> str:
    """FastAPI dependency: the id of a valid session, or a 401."""
    session_id = parse_bearer(request)
    now = time.monotonic()
    with _lock:
        fresh = _valid_until.get(session_id, 0) > now
    if not fresh:
        with db.connection() as conn:
            row = (
                conn.cursor()
                .execute(
                    "SELECT 1 FROM [app].[Session] WHERE SessionId = ? AND TurnstileOk = 1 "
                    "AND LastSeenAtUtc > DATEADD(DAY, -30, SYSUTCDATETIME())",
                    session_id,
                )
                .fetchone()
            )
            if not row:
                raise _unauthorised()
            conn.cursor().execute("UPDATE [app].[Session] SET LastSeenAtUtc = SYSUTCDATETIME() WHERE SessionId = ?", session_id)
        with _lock:
            if len(_valid_until) > 5000:
                _valid_until.clear()
            _valid_until[session_id] = now + CACHE_SECONDS
    request.state.session_id = session_id
    return session_id


def forget_cache() -> None:
    with _lock:
        _valid_until.clear()
