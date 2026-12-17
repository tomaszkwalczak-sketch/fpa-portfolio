"""AI limits, the daily money cap and the usage log (FORECAST_STUDIO.md section 6.4).

Limits, all counted in app.RateLimit so every replica sees the same numbers:
  * per session: 10 runs an hour (the counter in the top bar);
  * per network (a salted hash): 20 runs a day, so one person with new sessions cannot use up the day;
  * everybody together: plan.Setting AiDailyCap runs a day, and AiDailyBudgetUsd US dollars a day (UTC days).

A "run" is one click; a rejected answer may add a second call. Before every call its worst possible cost is written to app.AiUsage
and checked against the day's budget under an application lock, so calls made at the same moment cannot spend more than the budget
together. After the answer the row is replaced with the real tokens and cost. If no answer comes back and the call may still be
billed (a timeout), the reservation stays.

app.AiUsage holds the session, the feature, the model, tokens and cost. Never any text.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from . import settings
from .ai_models import Feature, Model
from .ratelimit import window_start

HOUR, DAY = 3600, 86_400
BUDGET_KEY, CAP_KEY = "AiDailyBudgetUsd", "AiDailyCap"


class Refused(Exception):
    """`reason`: "off", "session_limit", "network_limit" or "resting"."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Allowance:
    runs_left: int  # this hour, for this visitor
    reason: str | None  # why there is none


def _day_start() -> datetime:
    return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)


def _keys(session_id: str, network: str) -> tuple[tuple[str, int], ...]:
    return (f"ai:{session_id}", HOUR), (f"ai-net:{network}", DAY), ("ai-all", DAY)


def _count(cursor, key: str, window: int) -> int:
    row = cursor.execute(
        "SELECT RequestCount FROM [app].[RateLimit] WHERE RateLimitKey = ? AND WindowStartUtc = ?",
        key,
        window_start(datetime.now(UTC), window),
    ).fetchone()
    return int(row[0]) if row else 0


def _add(cursor, key: str, window: int) -> None:
    start = window_start(datetime.now(UTC), window)
    updated = cursor.execute(
        "UPDATE [app].[RateLimit] SET RequestCount = RequestCount + 1 OUTPUT inserted.RequestCount "
        "WHERE RateLimitKey = ? AND WindowStartUtc = ?",
        key,
        start,
    ).fetchall()
    if not updated:  # the AI keys are only written under the lock, so nobody else inserts this row now
        cursor.execute("INSERT INTO [app].[RateLimit] (RateLimitKey, WindowStartUtc, RequestCount) VALUES (?, ?, 1)", key, start)


def _caps(cursor) -> tuple[float, int]:
    """(US dollars a day, runs a day). Without the two settings the AI is off: no cap, no calls."""
    sql = "SELECT SettingKey, SettingValue FROM [plan].[Setting] WHERE SettingKey IN (?, ?)"
    found = dict(cursor.execute(sql, BUDGET_KEY, CAP_KEY).fetchall())
    try:
        budget, cap = float(found[BUDGET_KEY]), int(found[CAP_KEY])
    except (KeyError, ValueError) as exc:
        raise Refused("off") from exc
    if budget <= 0 or cap <= 0:
        raise Refused("off")
    return budget, cap


def _spent_today(cursor) -> float:
    row = cursor.execute("SELECT COALESCE(SUM(CostUsd), 0) FROM [app].[AiUsage] WHERE CreatedAtUtc >= ?", _day_start()).fetchone()
    return float(row[0])


def _lock(cursor) -> None:
    """One reservation at a time, until the transaction ends. A read has opened that transaction before this is called."""
    # NOCOUNT is a setting of the connection, which goes back into the pool: it is switched off again in the same batch
    result = cursor.execute(
        "SET NOCOUNT ON; DECLARE @r INT; EXEC @r = sp_getapplock @Resource = N'fpa-ai-budget', @LockMode = N'Exclusive', "
        "@LockOwner = N'Transaction', @LockTimeout = 10000; SELECT @r; SET NOCOUNT OFF;"
    ).fetchone()[0]
    if result < 0:
        raise Refused("off")  # nothing is spent without the lock


def _runs_left(cursor, session_id: str, network: str, cap: int) -> tuple[int, str | None]:
    used = [_count(cursor, key, window) for key, window in _keys(session_id, network)]
    left = [
        (settings.limit_ai_per_session_per_hour() - used[0], "session_limit"),
        (settings.limit_ai_per_network_per_day() - used[1], "network_limit"),
        (cap - used[2], "resting"),
    ]
    fewest, reason = min(left, key=lambda pair: pair[0])
    return max(0, fewest), reason if fewest <= 0 else None


def allowance(conn, session_id: str, network: str, cheapest_call_usd: float) -> Allowance:
    """What the top bar shows. Reads only."""
    cursor = conn.cursor()
    try:
        budget, cap = _caps(cursor)
    except Refused as exc:
        return Allowance(0, exc.reason)
    runs, reason = _runs_left(cursor, session_id, network, cap)
    if reason is None and _spent_today(cursor) + cheapest_call_usd > budget:
        return Allowance(0, "resting")
    return Allowance(runs, reason)


def reserve(conn, session_id: str, network: str, feature: Feature, model: Model, *, first: bool) -> int:
    """Writes the worst cost of one call and returns the usage row's id, or raises `Refused`. `first`: the first call of a run,
    which also counts against the run limits. The caller commits at once, which releases the lock."""
    cursor = conn.cursor()
    budget, cap = _caps(cursor)
    _lock(cursor)
    if first:
        _, reason = _runs_left(cursor, session_id, network, cap)
        if reason:
            raise Refused(reason)
    worst = round(model.worst_cost(feature), 6)
    if _spent_today(cursor) + worst > budget + 1e-9:
        raise Refused("resting")
    if first:
        for key, window in _keys(session_id, network):
            _add(cursor, key, window)
    row = cursor.execute(
        "INSERT INTO [app].[AiUsage] (SessionId, Feature, Model, InputTokens, OutputTokens, CostUsd) "
        "OUTPUT inserted.AiUsageId VALUES (?, ?, ?, ?, ?, ?)",
        session_id,
        feature.name if first else f"{feature.name}-retry",
        model.id,
        feature.max_input_tokens,
        model.max_tokens[feature.name],
        worst,
    ).fetchone()
    return int(row[0])


def settle(conn, usage_id: int, input_tokens: int, output_tokens: int, cost_usd: float) -> None:
    conn.cursor().execute(
        "UPDATE [app].[AiUsage] SET InputTokens = ?, OutputTokens = ?, CostUsd = ? WHERE AiUsageId = ?",
        input_tokens,
        output_tokens,
        round(cost_usd, 6),
        usage_id,
    )
