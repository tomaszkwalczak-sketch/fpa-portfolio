"""Sessions, Turnstile, rate limits and POST /calculate (FS-05 and the limits of milestone 4.1a).

Turnstile is checked against a fake local server that speaks Cloudflare's siteverify protocol, so nothing leaves the PC.
Tests marked `db` need FinanceHub and clean up every row they create.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from fastapi.testclient import TestClient

from app import context, sessions
from app.errors import ApiError
from app.ratelimit import DbLimiter, MemoryLimiter, window_start

SECRET = "unit-test-secret"


class FakeCloudflare(BaseHTTPRequestHandler):
    seen: list[dict] = []

    def do_POST(self):  # noqa: N802
        body = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
        FakeCloudflare.seen.append({k: v[0] for k, v in body.items()})
        ok = body.get("secret") == [SECRET] and body.get("response") == ["good-token"]
        payload = json.dumps({"success": ok, "error-codes": [] if ok else ["invalid-input-response"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


@pytest.fixture()
def fake_turnstile(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), FakeCloudflare)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    FakeCloudflare.seen = []
    monkeypatch.setenv("TURNSTILE_SECRET", SECRET)
    monkeypatch.setenv("TURNSTILE_VERIFY_URL", f"http://127.0.0.1:{server.server_port}/siteverify")
    yield server
    server.shutdown()


@pytest.fixture(autouse=True)
def _fresh_state():
    sessions.forget_cache()
    context.reset()
    from app import main

    main._open_limiter = None
    yield


def client() -> TestClient:
    from app.main import create_app

    return TestClient(create_app(), raise_server_exceptions=False)


def fake_ip() -> str:
    return ".".join(str(uuid.uuid4().int >> s & 255) for s in (0, 8, 16, 24))


# ----------------------------------------------------------------------------- Turnstile (no database)


def test_turnstile_accepts_only_what_cloudflare_accepts(fake_turnstile):
    from app import turnstile

    turnstile.verify("good-token")
    assert FakeCloudflare.seen[-1] == {"secret": SECRET, "response": "good-token"}  # no address, nothing else is sent
    with pytest.raises(ApiError) as bad:
        turnstile.verify("forged")
    assert bad.value.status == 403 and bad.value.code == "turnstile_failed"


def test_turnstile_fails_closed_when_cloudflare_cannot_be_reached(monkeypatch):
    from app import turnstile

    monkeypatch.setenv("TURNSTILE_SECRET", SECRET)
    monkeypatch.setenv("TURNSTILE_VERIFY_URL", "http://127.0.0.1:9/siteverify")  # nothing listens on port 9
    with pytest.raises(ApiError) as down:
        turnstile.verify("good-token")
    assert down.value.status == 503 and down.value.code == "turnstile_unavailable"


def test_without_a_secret_no_session_can_start(monkeypatch):
    from app import turnstile

    monkeypatch.delenv("TURNSTILE_SECRET", raising=False)
    with pytest.raises(ApiError) as e:
        turnstile.verify("good-token")
    assert e.value.status == 503 and "TURNSTILE" not in e.value.message


def test_session_start_checks_the_shape_of_the_token(fake_turnstile):
    c = client()
    assert c.post("/api/forecast/session", json={}).status_code == 422
    assert c.post("/api/forecast/session", json={"turnstileToken": ""}).status_code == 422
    assert c.post("/api/forecast/session", json={"turnstileToken": "x" * 3000}).status_code == 422
    assert FakeCloudflare.seen == []  # nothing reached Cloudflare


# ----------------------------------------------------------------------------- addresses and hashes (no database)


def test_the_caller_address_is_the_last_forwarded_entry():
    from starlette.requests import Request

    def req(xff):
        headers = [(b"x-forwarded-for", xff.encode())] if xff else []
        return Request({"type": "http", "headers": headers, "client": ("10.0.0.9", 1234)})

    assert sessions.client_ip(req("6.6.6.6, 203.0.113.7")) == "203.0.113.7"  # the first entry can be written by the caller
    assert sessions.client_ip(req("203.0.113.7")) == "203.0.113.7"
    assert sessions.client_ip(req("")) == "10.0.0.9"


def test_the_ip_hash_is_salted_daily_and_hides_the_address(monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET", SECRET)
    day1, day2 = datetime(2027, 3, 1, 12, tzinfo=UTC), datetime(2027, 3, 2, 12, tzinfo=UTC)
    h = sessions.ip_hash("203.0.113.7", day1)
    assert re.fullmatch(r"[0-9a-f]{64}", h) and "203" not in h
    assert h == sessions.ip_hash("203.0.113.7", day1.replace(hour=23))  # stable during a day
    assert h != sessions.ip_hash("203.0.113.7", day2)  # not linkable across days
    assert h != sessions.ip_hash("203.0.113.8", day1)
    monkeypatch.setenv("TURNSTILE_SECRET", "another-secret")
    assert h != sessions.ip_hash("203.0.113.7", day1)  # the secret is the salt


def test_the_web_server_writes_no_access_log():
    """Uvicorn's access log prints the caller's address on every request; no address may be stored anywhere."""
    dockerfile = (Path(__file__).resolve().parents[1] / "api" / "Dockerfile").read_text(encoding="utf-8")
    command = next(line for line in dockerfile.splitlines() if line.startswith("CMD "))
    assert '"--no-access-log"' in command


def test_bearer_parsing():
    from starlette.requests import Request

    def req(value):
        return Request({"type": "http", "headers": [(b"authorization", value.encode())] if value is not None else []})

    good = str(uuid.uuid4())
    assert sessions.parse_bearer(req(f"Bearer {good}")) == good
    for bad in (None, "", "Bearer", "Bearer nonsense", f"Basic {good}", f"Bearer {good}x"):
        with pytest.raises(ApiError) as e:
            sessions.parse_bearer(req(bad))
        assert e.value.status == 401 and e.value.code == "session_required"


# ----------------------------------------------------------------------------- limiters


def test_memory_limiter_counts_per_key_and_per_window():
    lim = MemoryLimiter(limit=3, window_seconds=60)
    for _ in range(3):
        lim.hit("a", now=120.0)
    with pytest.raises(ApiError) as e:
        lim.hit("a", now=121.0)
    assert e.value.status == 429 and e.value.code == "rate_limited"
    assert e.value.headers["Retry-After"] == "60" and "try again in 1 minute." in e.value.message
    lim.hit("b", now=121.0)  # another caller is not affected
    lim.hit("a", now=180.0)  # the next window starts clean


def test_memory_limiter_does_not_grow_without_bound():
    lim = MemoryLimiter(limit=5, window_seconds=60, max_keys=50)
    for i in range(500):
        lim.hit(f"ip{i}", now=1000.0 + (i // 100) * 60)
    assert len(lim._counts) <= 150


def test_the_retry_message_speaks_in_minutes():
    from app.ratelimit import too_many

    assert "in 1 minute." in too_many(5).message
    assert "in 3 minutes." in too_many(121).message
    assert "in 60 minutes." in too_many(3600).message


def test_window_start_rounds_down():
    assert window_start(datetime(2027, 1, 1, 10, 7, 33, tzinfo=UTC), 3600) == datetime(2027, 1, 1, 10, 0)
    assert window_start(datetime(2027, 1, 1, 10, 7, 33, tzinfo=UTC), 60) == datetime(2027, 1, 1, 10, 7)


@pytest.fixture()
def tidy():
    """Remembers what a test wrote to app.Session and app.RateLimit and removes it afterwards."""
    from app import db

    made = {"sessions": [], "keys": []}
    yield made
    with db.connection() as conn:
        cur = conn.cursor()
        for sid in made["sessions"]:
            cur.execute("DELETE FROM [app].[Session] WHERE SessionId = ?", sid)
        for key in made["keys"]:
            cur.execute("DELETE FROM [app].[RateLimit] WHERE RateLimitKey = ?", key)


@pytest.mark.db
def test_db_limiter_counts_in_the_table_and_resets_per_window(tidy):
    from app import db

    key = f"test:{uuid.uuid4()}"
    tidy["keys"].append(key)
    now = datetime(2027, 1, 1, 10, 7, 30, tzinfo=UTC)
    with db.connection() as conn:
        lim = DbLimiter(conn)
        for _ in range(3):
            lim.hit(key, 60, 3, now=now)
        with pytest.raises(ApiError) as e:
            lim.hit(key, 60, 3, now=now)
        assert e.value.status == 429 and e.value.headers["Retry-After"] == "31"
        row = conn.cursor().execute("SELECT RequestCount FROM [app].[RateLimit] WHERE RateLimitKey = ?", key).fetchone()
        assert row[0] == 4
        lim.hit(key, 60, 3, now=now + timedelta(seconds=40))  # the next window


@pytest.mark.db
def test_db_limiter_is_shared_between_connections(tidy):
    """The limit lives in the table, so two replicas (two connections) add up to one count."""
    from app import db

    key = f"test:{uuid.uuid4()}"
    tidy["keys"].append(key)
    now = datetime.now(UTC)
    with db.connect() as a, db.connect() as b:
        DbLimiter(a).hit(key, 3600, 2, now=now)
        a.commit()
        DbLimiter(b).hit(key, 3600, 2, now=now)
        b.commit()
        with pytest.raises(ApiError):
            DbLimiter(a).hit(key, 3600, 2, now=now)


# ----------------------------------------------------------------------------- sessions, FS-05


def start(c, ip=None, token="good-token", tidy_made=None):
    r = c.post("/api/forecast/session", json={"turnstileToken": token}, headers={"X-Forwarded-For": ip or fake_ip()})
    if tidy_made is not None and r.status_code == 200:
        tidy_made["sessions"].append(r.json()["sessionToken"])
    return r


@pytest.mark.db
def test_a_session_is_a_random_id_and_stores_no_personal_data(fake_turnstile, tidy):
    from app import db

    c, ip = client(), "198.51.100.23"
    a, b = start(c, ip, tidy_made=tidy), start(c, ip, tidy_made=tidy)
    digest = sessions.ip_hash(ip)
    tidy["keys"].append(f"session:{digest}")
    assert a.status_code == b.status_code == 200
    ta, tb = a.json()["sessionToken"], b.json()["sessionToken"]
    assert ta != tb and uuid.UUID(ta).version == 4 and uuid.UUID(tb).version == 4
    with db.connection() as conn:
        rows = conn.cursor().execute("SELECT * FROM [app].[Session] WHERE SessionId = ?", ta).fetchall()
    assert len(rows) == 1
    session_id, created, last_seen, ip_hash, ok = rows[0]
    assert ok is True or ok == 1
    assert ip_hash == digest and re.fullmatch(r"[0-9a-f]{64}", ip_hash)
    assert ip not in " ".join(str(v) for v in rows[0])  # the address itself is nowhere in the row
    assert [row for row in FakeCloudflare.seen if "remoteip" in row] == []  # and was not sent to Cloudflare either


@pytest.mark.db
def test_a_refused_token_makes_no_session(fake_turnstile, tidy):
    from app import db

    c, ip = client(), fake_ip()
    tidy["keys"].append(f"session:{sessions.ip_hash(ip)}")
    r = start(c, ip, token="forged")
    assert r.status_code == 403 and r.json()["code"] == "turnstile_failed" and len(r.json()["errorId"]) == 12
    with db.connection() as conn:
        count = conn.cursor().execute("SELECT COUNT(*) FROM [app].[Session] WHERE IpHash = ?", sessions.ip_hash(ip)).fetchone()[0]
    assert count == 0


@pytest.mark.db
def test_starting_sessions_is_rate_limited_per_address(fake_turnstile, tidy, monkeypatch):
    monkeypatch.setenv("LIMIT_SESSION_START_PER_HOUR", "3")
    c, ip = client(), fake_ip()
    tidy["keys"].append(f"session:{sessions.ip_hash(ip)}")
    codes = [start(c, ip, tidy_made=tidy).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    last = start(c, ip)
    assert last.status_code == 429 and "try again in" in last.json()["message"] and int(last.headers["retry-after"]) > 0
    other = fake_ip()
    tidy["keys"].append(f"session:{sessions.ip_hash(other)}")
    assert start(c, other, tidy_made=tidy).status_code == 200  # another address is not affected
    seen_before = len(FakeCloudflare.seen)
    start(c, ip)
    assert len(FakeCloudflare.seen) == seen_before  # a limited caller does not reach Cloudflare


@pytest.mark.db
def test_a_spoofed_first_forwarded_entry_does_not_change_the_identity(fake_turnstile, tidy):
    from app import db

    c = client()
    real = fake_ip()
    tidy["keys"].append(f"session:{sessions.ip_hash(real)}")
    tokens = []
    for spoof in ("1.1.1.1", "2.2.2.2"):
        r = c.post("/api/forecast/session", json={"turnstileToken": "good-token"}, headers={"X-Forwarded-For": f"{spoof}, {real}"})
        tokens.append(r.json()["sessionToken"])
        tidy["sessions"].append(tokens[-1])
    with db.connection() as conn:
        hashes = {conn.cursor().execute("SELECT IpHash FROM [app].[Session] WHERE SessionId = ?", t).fetchone()[0] for t in tokens}
    assert hashes == {sessions.ip_hash(real)}


# ----------------------------------------------------------------------------- POST /calculate


@pytest.fixture()
def session(fake_turnstile, tidy):
    c = client()
    ip = fake_ip()
    tidy["keys"].append(f"session:{sessions.ip_hash(ip)}")
    r = start(c, ip, tidy_made=tidy)
    assert r.status_code == 200
    token = r.json()["sessionToken"]
    tidy["keys"].append(f"calc:{token}")
    return c, {"Authorization": f"Bearer {token}"}, token


@pytest.mark.db
def test_calculate_needs_a_session(fake_turnstile):
    c = client()
    for headers in ({}, {"Authorization": "Bearer nonsense"}, {"Authorization": f"Bearer {uuid.uuid4()}"}):
        r = c.post("/api/forecast/calculate", json={}, headers=headers)
        assert r.status_code == 401 and r.json()["code"] == "session_required"
    assert c.get("/api/forecast/drivers/default").status_code == 401


@pytest.mark.db
def test_calculate_with_default_drivers_equals_the_engine(session):
    from engine import calculate_all

    c, headers, _ = session
    r = c.post("/api/forecast/calculate", json={}, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    ctx = context.get()
    assert body["engineVersion"] == "1.2.0" and body["asOf"] == ctx.history.as_of.isoformat()
    assert body["months"] == [m.isoformat() for m in ctx.history.months] and len(body["months"]) == 12
    assert [s["id"] for s in body["scenarios"]] == ["base", "up", "down"] and body["selected"] == "base"
    direct = calculate_all(ctx.history, ctx.defaults, [], ctx.settings)
    for s in body["scenarios"]:
        assert s["kpis"]["revenue"] == pytest.approx(direct[s["id"]].kpis.revenue)
        assert s["series"]["cash"] == pytest.approx(direct[s["id"]].cash.close)
        assert len(s["series"]["revenue"]) == 12 and len(s["covenants"]) == 4
    detail = body["detail"]
    assert set(detail["pl"]) >= {"4010", "6010", "5010"} and all(len(v) == 12 for v in detail["pl"].values())
    assert detail["cash"]["closing"] == pytest.approx(direct["base"].cash.close)
    assert body["worstCase"] and body["worstCase"][0]["lowestLtmScenario"] in ("base", "up", "down")


@pytest.mark.db
def test_calculate_returns_the_selected_scenario_and_adjustment_cells(session):
    c, headers, _ = session
    adj = {"id": 7, "acc": "6040", "months": [2, 3], "type": "decrease", "unit": "pct", "amount": 10, "comment": "test"}
    r = c.post("/api/forecast/calculate", json={"selected": "down", "adjustments": [adj]}, headers=headers).json()
    assert r["selected"] == "down"
    assert {k: [e["id"] for e in v] for k, v in r["detail"]["adjustmentCells"].items()} == {"6040|2": [7], "6040|3": [7]}
    assert all(e["amount"] < 0 for v in r["detail"]["adjustmentCells"].values() for e in v)
    base = c.post("/api/forecast/calculate", json={}, headers=headers).json()
    assert r["scenarios"][2]["kpis"]["ebitda"] > base["scenarios"][2]["kpis"]["ebitda"]  # the same scenario: a saving raises EBITDA
    # defaults can be fetched, edited and sent back
    d = c.get("/api/forecast/drivers/default", headers=headers).json()
    d["regions"][0]["nb"] *= 2
    more = c.post("/api/forecast/calculate", json={"drivers": d}, headers=headers).json()
    assert more["scenarios"][0]["kpis"]["revenue"] > base["scenarios"][0]["kpis"]["revenue"]
    custom = c.post(
        "/api/forecast/calculate",
        json={"custom": [{"id": "ai1", "name": "AI scenario 1", "drivers": d}], "selected": "ai1"},
        headers=headers,
    ).json()
    assert [s["id"] for s in custom["scenarios"]] == ["base", "up", "down", "ai1"] and custom["scenarios"][3]["name"] == "AI scenario 1"


@pytest.mark.db
def test_bad_input_is_refused_in_plain_english(session):
    c, headers, _ = session
    d = c.get("/api/forecast/drivers/default", headers=headers).json()
    d["seasNB"] = d["seasNB"][:5]
    r = c.post("/api/forecast/calculate", json={"drivers": d}, headers=headers)
    assert r.status_code == 422 and r.json()["code"] == "invalid_input" and len(r.json()["errorId"]) == 12
    assert "seasNB" in r.json()["message"] and "Traceback" not in r.text
    d = c.get("/api/forecast/drivers/default", headers=headers).json()
    d["regions"] = d["regions"][:2]
    r = c.post("/api/forecast/calculate", json={"drivers": d}, headers=headers)
    assert r.status_code == 422 and "regions" in r.json()["message"]
    assert c.post("/api/forecast/calculate", json={"selected": "nope"}, headers=headers).status_code == 422
    assert c.post("/api/forecast/calculate", json={"surprise": 1}, headers=headers).status_code == 422
    big = c.post(
        "/api/forecast/calculate",
        content=b'{"selected":"' + b"x" * 600_000 + b'"}',
        headers={**headers, "Content-Type": "application/json"},
    )
    assert big.status_code == 413 and big.json()["code"] == "too_large"


@pytest.mark.db
def test_calculate_is_rate_limited_per_session(session, monkeypatch):
    monkeypatch.setenv("LIMIT_CALCULATE_PER_MINUTE", "4")
    c, headers, token = session
    codes = [c.post("/api/forecast/calculate", json={}, headers=headers).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 200, 429]
    r = c.post("/api/forecast/calculate", json={}, headers=headers)
    assert r.status_code == 429 and r.json()["code"] == "rate_limited" and "try again in" in r.json()["message"]
    assert 1 <= int(r.headers["retry-after"]) <= 61
    # another session has its own allowance
    other = client()
    ip = fake_ip()
    t = start(other, ip).json()["sessionToken"]
    from app import db

    try:
        assert other.post("/api/forecast/calculate", json={}, headers={"Authorization": f"Bearer {t}"}).status_code == 200
    finally:
        with db.connection() as conn:
            conn.cursor().execute("DELETE FROM [app].[Session] WHERE SessionId = ?", t)
            conn.cursor().execute(
                "DELETE FROM [app].[RateLimit] WHERE RateLimitKey IN (?, ?)", f"calc:{t}", f"session:{sessions.ip_hash(ip)}"
            )


def test_open_routes_have_a_per_address_brake(monkeypatch):
    monkeypatch.setenv("LIMIT_OPEN_PER_MINUTE", "5")
    c = client()
    ip = fake_ip()
    codes = [c.get("/api/forecast/health", headers={"X-Forwarded-For": ip}).status_code for _ in range(7)]
    assert codes == [200] * 5 + [429] * 2
    assert c.get("/api/forecast/health", headers={"X-Forwarded-For": fake_ip()}).status_code == 200


@pytest.mark.db
def test_calculate_speed_when_warm(session):
    """Target (FORECAST_STUDIO.md section 9): p95 below 300 ms when warm. This measures the whole request on this PC
    (session check, rate-limit write, four scenarios), without the network."""
    import statistics
    import time

    c, headers, _ = session
    c.post("/api/forecast/calculate", json={}, headers=headers)  # warm: the history is cached after the first call
    times = []
    for _ in range(60):
        t = time.perf_counter()
        assert c.post("/api/forecast/calculate", json={}, headers=headers).status_code == 200
        times.append((time.perf_counter() - t) * 1000)
    times.sort()
    p50, p95 = statistics.median(times), times[int(len(times) * 0.95) - 1]
    print(f"\n/calculate warm: p50 {p50:.1f} ms, p95 {p95:.1f} ms, max {times[-1]:.1f} ms (60 calls)")
    assert p95 < 300


def test_every_answer_carries_the_apis_own_time():
    """Server-Timing lets the smoke test judge the API's time apart from the network. No database needed (health, and a 401)."""
    import re

    c = client()
    for response in (c.get("/api/forecast/health", headers={"X-Forwarded-For": fake_ip()}), c.post("/api/forecast/calculate", json={})):
        assert re.fullmatch(r"app;dur=\d+(\.\d+)?", response.headers["server-timing"])
