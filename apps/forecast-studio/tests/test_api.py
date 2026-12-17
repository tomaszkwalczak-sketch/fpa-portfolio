"""API tests of milestone 4.0 (health, CORS, bootstrap); sessions and calculate are in test_sessions.py.

The first group needs no database; the `db` group needs FinanceHub (local or Azure)."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient


def make_client():
    from app.main import create_app

    return TestClient(create_app(), raise_server_exceptions=False)


def test_health_is_ok_and_does_not_need_a_database(monkeypatch):
    monkeypatch.delenv("FINANCEHUB_CONN", raising=False)
    r = make_client().get("/api/forecast/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "engineVersion": "1.2.0"}


def test_cors_allows_only_the_configured_origin():
    client = make_client()
    ok = client.get("/api/forecast/health", headers={"Origin": "https://site.example"})
    assert ok.headers.get("access-control-allow-origin") == "https://site.example"
    other = client.get("/api/forecast/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_cors_preflight_for_the_configured_origin():
    r = make_client().options(
        "/api/forecast/bootstrap",
        headers={"Origin": "https://site.example", "Access-Control-Request-Method": "GET"},
    )
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "https://site.example"


def test_no_origin_configured_means_no_cors_header(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "")
    r = make_client().get("/api/forecast/health", headers={"Origin": "https://site.example"})
    assert "access-control-allow-origin" not in r.headers


def test_bootstrap_failure_is_plain_english_with_an_error_id_and_keeps_cors(monkeypatch):
    from app import db

    monkeypatch.setattr(db, "_pool", [])  # a connection left open by an earlier test would still answer
    monkeypatch.delenv("FINANCEHUB_CONN", raising=False)
    r = make_client().get("/api/forecast/bootstrap", headers={"Origin": "https://site.example"})
    assert r.status_code == 503
    body = r.json()
    assert body["code"] == "data_unavailable" and len(body["errorId"]) == 12
    assert "FINANCEHUB_CONN" not in r.text  # no internals in the answer
    assert r.headers["access-control-allow-origin"] == "https://site.example"


@pytest.mark.db
def test_bootstrap_equals_a_direct_query():
    from app import db

    conn = db.connect()
    as_of = conn.cursor().execute("SELECT ActualsThrough FROM demo.SyntheticDataNotice").fetchone()[0]
    revenue = (
        conn.cursor()
        .execute(
            "SELECT SUM(f.Amount) FROM rpt.Financials f JOIN rpt.Account a ON a.AccountKey = f.AccountKey "
            "JOIN rpt.Scenario s ON s.ScenarioKey = f.ScenarioKey "
            "WHERE s.ScenarioType = 'Actual' AND a.IsRevenue = 1 AND f.DateKey = ?",
            int(as_of.strftime("%Y%m%d")),
        )
        .fetchone()[0]
    )
    conn.close()
    r = make_client().get("/api/forecast/bootstrap")
    assert r.status_code == 200
    data = r.json()
    assert data["asOfMonth"] == as_of.strftime("%Y-%m") and data["asOfDate"] == as_of.isoformat()
    assert Decimal(str(data["lastActualRevenue"])) == Decimal(revenue) > 0
    assert data["syntheticData"] is True
