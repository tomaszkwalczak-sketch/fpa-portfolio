"""The AI limits and the daily money cap on a database (FS-50, FS-51), on a throw-away database FinanceHub_ai (seed state), dropped
afterwards. The limits run under the app's own database role. No AI and no key: the one end-to-end call goes to a local fake."""

from __future__ import annotations

import contextlib
import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for folder in ("database/tools", "database/jobs", "database/seed"):
    sys.path.insert(0, str(ROOT / folder))

from test_ai_client import KEY, SECRET_TEXT, FakeApi, ask, fake_api, message  # noqa: E402, F401  (fixture)
from test_publish import as_role_forecast  # noqa: E402
from test_sessions import client, fake_ip, fake_turnstile, start  # noqa: E402, F401  (fixture)

from app import ai_budget  # noqa: E402
from app.ai_models import FEATURES, MODELS  # noqa: E402

pyodbc = pytest.importorskip("pyodbc")
pytestmark = pytest.mark.db

DB = "FinanceHub_ai"
SONNET = MODELS["claude-sonnet-5-5"]
BRIDGE = FEATURES["bridge"]
WORST = round(SONNET.worst_cost(BRIDGE), 6)


@pytest.fixture(scope="module")
def ai_db():
    from app import db, settings

    settings.load_env()
    if not os.environ.get("FINANCEHUB_CONN"):
        pytest.skip("FINANCEHUB_CONN is not set")
    import build_seed_db

    try:
        conn_string = build_seed_db.ensure(DB, rebuild=True)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot build {DB}: {exc}")
    patch = pytest.MonkeyPatch()
    patch.setenv("FINANCEHUB_CONN", conn_string)
    db.close_pool()
    yield conn_string
    db.close_pool()
    patch.undo()
    build_seed_db.drop_database(DB)


class Database:
    def __init__(self, conn_string: str):
        self.conn_string = conn_string

    def run(self, sql: str, *params):
        with contextlib.closing(pyodbc.connect(self.conn_string, autocommit=True)) as conn:
            cursor = conn.cursor().execute(sql, *params)
            return cursor.fetchall() if cursor.description else []

    def setting(self, key: str, value) -> None:
        self.run("UPDATE [plan].[Setting] SET SettingValue = ? WHERE SettingKey = ?", str(value), key)


@pytest.fixture
def database(ai_db, monkeypatch):
    monkeypatch.delenv("LIMIT_AI_PER_SESSION_PER_HOUR", raising=False)
    monkeypatch.delenv("LIMIT_AI_PER_NETWORK_PER_DAY", raising=False)
    d = Database(ai_db)
    d.run("DELETE FROM [app].[AiUsage]")
    d.run("DELETE FROM [app].[RateLimit]")
    d.setting("AiDailyCap", 60)
    d.setting("AiDailyBudgetUsd", "0.60")
    return d


@pytest.fixture
def app_conn(database):
    """A connection that is the app: only what role_forecast may do."""
    with contextlib.closing(pyodbc.connect(database.conn_string, autocommit=False)) as conn:
        with as_role_forecast(conn):
            yield conn


def run(conn, session=None, network="net-a", first=True, feature=BRIDGE) -> int:
    try:
        usage_id = ai_budget.reserve(conn, session or str(uuid.uuid4()), network, feature, SONNET, first=first)
    except ai_budget.Refused:
        conn.rollback()
        raise
    conn.commit()
    return usage_id


def why(conn, **kwargs) -> str:
    with pytest.raises(ai_budget.Refused) as exc:
        run(conn, **kwargs)
    return exc.value.reason


def left(conn, session, network="net-a") -> tuple[int, str | None]:
    found = ai_budget.allowance(conn, session, network, WORST)
    conn.commit()
    return found.runs_left, found.reason


def test_the_migration_gives_the_two_settings(database):
    rows = dict(database.run("SELECT SettingKey, SettingValue FROM [plan].[Setting] WHERE SettingKey LIKE 'Ai%'"))
    assert rows == {"AiDailyCap": "60", "AiDailyBudgetUsd": "0.60"}


def test_ten_runs_an_hour_for_one_session(database, app_conn):
    me = str(uuid.uuid4())
    assert left(app_conn, me) == (10, None)
    for _ in range(10):
        run(app_conn, session=me)
    assert left(app_conn, me) == (0, "session_limit")
    assert why(app_conn, session=me) == "session_limit"
    run(app_conn)  # another visitor is not affected
    assert database.run("SELECT COUNT(*) FROM [app].[AiUsage]")[0][0] == 11


def test_new_sessions_on_one_network_do_not_give_new_runs(app_conn):
    for _ in range(20):
        run(app_conn, network="one-office")
    assert why(app_conn, network="one-office") == "network_limit"
    run(app_conn, network="elsewhere")


def test_the_daily_run_cap_is_for_everybody(database, app_conn):
    database.setting("AiDailyCap", 3)
    for n in range(3):
        run(app_conn, network=f"net-{n}")
    me = str(uuid.uuid4())
    assert why(app_conn, session=me, network="net-new") == "resting"
    assert left(app_conn, me, "net-new") == (0, "resting")


def test_the_worst_cost_is_reserved_and_the_real_cost_replaces_it(database, app_conn):
    database.setting("AiDailyBudgetUsd", f"{WORST * 2:.6f}")
    first = run(app_conn)
    second = run(app_conn)
    assert why(app_conn) == "resting"  # two worst cases fill the day
    row = database.run("SELECT InputTokens, OutputTokens, CostUsd, Feature, Model FROM [app].[AiUsage] WHERE AiUsageId = ?", first)[0]
    assert (row[0], row[1], float(row[2]), row[3], row[4]) == (BRIDGE.max_input_tokens, 300, WORST, "bridge", "claude-sonnet-5-5")
    for usage_id in (first, second):
        ai_budget.settle(app_conn, usage_id, 700, 80, 0.0022)
    app_conn.commit()
    run(app_conn)  # the day has room again
    assert float(database.run("SELECT CostUsd FROM [app].[AiUsage] WHERE AiUsageId = ?", first)[0][0]) == 0.0022


def test_a_second_attempt_costs_money_but_is_not_a_second_run(database, app_conn):
    me = str(uuid.uuid4())
    run(app_conn, session=me)
    run(app_conn, session=me, first=False)
    assert left(app_conn, me) == (9, None)
    assert sorted(r[0] for r in database.run("SELECT Feature FROM [app].[AiUsage]")) == ["bridge", "bridge-retry"]


def test_a_refused_run_does_not_use_up_the_visitors_allowance(database, app_conn):
    database.setting("AiDailyBudgetUsd", "0.000001")
    me = str(uuid.uuid4())
    assert why(app_conn, session=me) == "resting"
    database.setting("AiDailyBudgetUsd", "0.60")
    assert left(app_conn, me) == (10, None)


def test_only_todays_spend_counts(database, app_conn):
    database.run(
        "INSERT INTO [app].[AiUsage] (Feature, Model, InputTokens, OutputTokens, CostUsd, CreatedAtUtc) "
        "VALUES (N'bridge', N'claude-sonnet-5-5', 1, 1, 0.60, DATEADD(DAY, -1, SYSUTCDATETIME()))"
    )
    run(app_conn)


@pytest.mark.parametrize("key, value", [("AiDailyCap", "0"), ("AiDailyBudgetUsd", "0"), ("AiDailyCap", "many")])
def test_a_setting_at_zero_or_unreadable_switches_the_ai_off(database, app_conn, key, value):
    database.setting(key, value)
    me = str(uuid.uuid4())
    assert why(app_conn, session=me) == "off" and left(app_conn, me) == (0, "off")


def test_the_connection_is_left_as_it_was_found(database):
    """The app reuses its connections: a reservation must not change how a later statement on the same one reports its rows."""
    with contextlib.closing(pyodbc.connect(database.conn_string, autocommit=False)) as conn:
        run(conn)
        cursor = conn.cursor().execute("UPDATE [app].[AiUsage] SET CostUsd = CostUsd WHERE AiUsageId = -1")
        assert cursor.rowcount == 0
        conn.rollback()


def test_calls_made_at_the_same_moment_cannot_spend_more_than_the_budget(database):
    database.setting("AiDailyBudgetUsd", f"{WORST * 5:.6f}")

    def attempt(n: int) -> bool:
        with contextlib.closing(pyodbc.connect(database.conn_string, autocommit=False)) as conn:
            try:
                run(conn, network=f"net-{n}")
                return True
            except ai_budget.Refused:
                return False

    with ThreadPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(attempt, range(24)))
    assert sum(results) == 5
    assert float(database.run("SELECT SUM(CostUsd) FROM [app].[AiUsage]")[0][0]) == pytest.approx(WORST * 5)


# ----------------------------------------------------------------------------- over HTTP, and one whole call


def test_the_status_route_counts_down(database, fake_turnstile, monkeypatch):  # noqa: F811
    c, ip = client(), fake_ip()
    assert c.get("/api/forecast/ai/status").status_code == 401
    token = start(c, ip).json()["sessionToken"]
    headers = {"Authorization": f"Bearer {token}", "X-Forwarded-For": ip}

    def status() -> dict:
        r = c.get("/api/forecast/ai/status", headers=headers)
        assert r.status_code == 200
        return r.json()

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    off = {"available": False, "reason": "off", "message": "AI is switched off at the moment.", "runsLeft": 0, "runsPerHour": 10}
    assert status() == off
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    assert status() == {"available": True, "reason": None, "message": None, "runsLeft": 10, "runsPerHour": 10}
    with contextlib.closing(pyodbc.connect(database.conn_string, autocommit=False)) as conn:
        run(conn, session=token)
    assert status()["runsLeft"] == 9
    database.setting("AiDailyCap", 1)
    answer = status()
    assert (answer["available"], answer["reason"], answer["message"]) == (False, "resting", "AI is resting for today.")


def test_a_whole_call_is_logged_with_its_tokens_and_cost_and_no_text(database, fake_api):  # noqa: F811
    FakeApi.script = [(200, message({"items": []}), 0)]
    assert ask(check=None).items == []
    [row] = database.run("SELECT Feature, Model, InputTokens, OutputTokens, CostUsd FROM [app].[AiUsage]")
    assert (row[0], row[1], row[2], row[3], float(row[4])) == ("commentary", "claude-sonnet-5-5", 1000, 100, 0.003)
    everything = " ".join(str(v) for v in database.run("SELECT * FROM [app].[AiUsage]")[0])
    assert KEY not in everything and SECRET_TEXT not in everything
