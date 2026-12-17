"""Rate limits (FORECAST_STUDIO.md sections 6.4 and 7).

Two kinds, on purpose:
  * `DbLimiter`: fixed windows counted in app.RateLimit, one row per key and window. Every replica of the API sees the same
    numbers, so the limits hold however many replicas run. Used per session and per IP hash.
  * `MemoryLimiter`: counts in the process only. Used for the routes that need no session (/health, /bootstrap) so that a flood
    does not become a flood of database writes. It is a per-replica brake, not a guarantee.
Both answer with the seconds until the window ends, which becomes "try again in N minutes".
"""

from __future__ import annotations

import math
import threading
import time
from datetime import UTC, datetime, timedelta

import pyodbc

from .errors import ApiError


def too_many(retry_seconds: int) -> ApiError:
    minutes = max(1, math.ceil(retry_seconds / 60))
    unit = "minute" if minutes == 1 else "minutes"
    return ApiError(
        429,
        "rate_limited",
        f"You are going a little fast. Please try again in {minutes} {unit}.",
        headers={"Retry-After": str(max(1, retry_seconds))},
    )


def window_start(now: datetime, seconds: int) -> datetime:
    epoch = int(now.timestamp())
    return datetime.fromtimestamp(epoch - epoch % seconds, tz=UTC).replace(tzinfo=None)  # naive UTC, like DATETIME2 columns


class DbLimiter:
    """app.RateLimit(RateLimitKey, WindowStartUtc, RequestCount). The key names the scope and the owner: `calc:<session id>`."""

    def __init__(self, conn):
        self.conn = conn

    def hit(self, key: str, window_seconds: int, limit: int, now: datetime | None = None) -> None:
        """Counts one request; raises a 429 ApiError when this window already holds `limit` requests."""
        now = now or datetime.now(UTC)
        start = window_start(now, window_seconds)
        count = self._increment(key, start)
        if count > limit:
            end = start + timedelta(seconds=window_seconds)
            raise too_many(int((end - now.replace(tzinfo=None)).total_seconds()) + 1)

    def _increment(self, key: str, start: datetime) -> int:
        cur = self.conn.cursor()
        update = (
            "UPDATE [app].[RateLimit] SET RequestCount = RequestCount + 1 OUTPUT inserted.RequestCount "
            "WHERE RateLimitKey = ? AND WindowStartUtc = ?"
        )
        row = cur.execute(update, key, start).fetchone()
        if row:
            return int(row[0])
        try:
            cur.execute("INSERT INTO [app].[RateLimit] (RateLimitKey, WindowStartUtc, RequestCount) VALUES (?, ?, 1)", key, start)
            return 1
        except pyodbc.IntegrityError:  # another request created the row a moment ago
            return int(cur.execute(update, key, start).fetchone()[0])


class MemoryLimiter:
    def __init__(self, limit: int, window_seconds: int = 60, max_keys: int = 20000):
        self.limit, self.window, self.max_keys = limit, window_seconds, max_keys
        self._counts: dict[str, tuple[int, int]] = {}  # key -> (window number, count)
        self._lock = threading.Lock()

    def hit(self, key: str, now: float | None = None) -> None:
        now = now if now is not None else time.time()
        number = int(now // self.window)
        with self._lock:
            if len(self._counts) > self.max_keys:  # drop finished windows; the table never grows without bound
                self._counts = {k: v for k, v in self._counts.items() if v[0] == number}
            seen, count = self._counts.get(key, (number, 0))
            count = count + 1 if seen == number else 1
            self._counts[key] = (number, count)
        if count > self.limit:
            raise too_many(int((number + 1) * self.window - now) + 1)
