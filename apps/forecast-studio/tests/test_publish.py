"""Publishing (milestone 4.7; FS-41, FS-42, FS-43, FS-45).

The first part needs no database: the text filter and the check rows. The second runs on a throw-away database FinanceHub_publish
(seed state, with a baseline run written by the real baseline job and a fake fitter), dropped afterwards: the whole workflow over
HTTP, what Power BI would read, the limits, and the same publish under the app's own database role.
"""

from __future__ import annotations

import contextlib
import os
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
for folder in ("database/tools", "database/jobs", "database/seed", "apps/forecast-studio/jobs/baseline"):
    sys.path.insert(0, str(ROOT / folder))

from test_engine import drivers  # noqa: E402
from test_engine_golden import fixture_history  # noqa: E402
from test_sessions import client, fake_ip, fake_turnstile, start  # noqa: E402, F401  (fixture)

from app import checks, textfilter  # noqa: E402
from app.attention import AttentionItem  # noqa: E402
from app.schemas import AckIn  # noqa: E402
from engine import Adjustment, calculate_all  # noqa: E402

API = "/api/forecast"
DB = "FinanceHub_publish"


# ----------------------------------------------------------------------------- the text filter


@pytest.mark.parametrize(
    "text",
    ["Board case", "Q2 re-forecast: churn 5% (EMEA)", "Plan 2026-2027", "Zażółć gęślą jaźń", "Cost €1.2M, +3.5%", "Class grape assess"],
)
def test_ordinary_names_and_comments_pass(text):
    assert textfilter.clean(f"  {text}  ", "comment", 200) == text


@pytest.mark.parametrize(
    "text, why",
    [
        ("see https://example.org", "link"),
        ("go to www.example", "link"),
        ("my-shop.com is better", "link"),
        ("mail me@example", "common punctuation only"),
        ("★ FC Dec-26", "common punctuation only"),
        ("<b>bold</b>", "common punctuation only"),
        ("call 600 123 456", "phone number"),
        ("+48 (600) 123-456", "phone number"),
        ("1234567", "phone number"),
        ("what the fuck", "other words"),
        ("Sh1t plan", "other words"),
        ("kurwa", "other words"),
        ("x" * 21, "at most 20"),
    ],
)
def test_the_filter_says_why_it_refuses(text, why):
    with pytest.raises(textfilter.TextError, match=why):
        textfilter.clean(text, "nickname", 20 if len(text) <= 20 or set(text) == {"x"} else 200)


# ----------------------------------------------------------------------------- the check rows (engine fixtures)


@pytest.fixture(scope="module")
def engine_results():
    history, settings = fixture_history()
    return history, calculate_all(history, drivers("defaults"), [], settings), settings


def rows_for(engine_results, items=(), adjustments=(), acks=(), problem=None):
    history, results, _ = engine_results
    return checks.build(history, results, "base", list(items), list(adjustments), list(acks), problem)


def test_a_clean_forecast_has_only_passing_rows(engine_results):
    rows = rows_for(engine_results)
    assert {r.status for r in rows} == {"pass"} and not checks.blockers(rows)
    assert [r.id for r in rows] == ["complete", "negative", "adjustments", "drivers", "notes"]


def test_a_warning_blocks_until_it_has_a_comment(engine_results):
    note = AttentionItem("cov-down", "red", "Downside scenario breaks a covenant", {"page": "cash", "scenario": "down"})
    [row] = checks.blockers(rows_for(engine_results, [note]))
    assert (row.id, row.status, row.noteId, row.comment) == ("cov-down", "warning", "cov-down", None)
    ack = AckIn(noteId="cov-down", text=note.text, comment="Board knows; waiver agreed")
    rows = rows_for(engine_results, [note], acks=[ack])
    assert not checks.blockers(rows)
    assert next(r for r in rows if r.id == "cov-down").comment == "Board knows; waiver agreed"


def test_an_uncommented_driver_fails_and_a_comment_settles_it(engine_results):
    note = AttentionItem("drv-0-churnA", "amber", "EMEA churn of 9.0% a year is 40% above x (6.4%), with no comment", {"page": "drivers"})
    [row] = checks.blockers(rows_for(engine_results, [note]))
    assert row.status == "fail" and not row.text.endswith("with no comment")
    assert not checks.blockers(rows_for(engine_results, [note], acks=[AckIn(noteId=note.id, text=note.text, comment="Lost a client")]))


def test_information_notes_are_not_checks_and_a_payload_problem_fails(engine_results):
    info = AttentionItem("fallback", "info", "AutoARIMA could not fit 1 series", {"page": "baseline"})
    assert "fallback" not in [r.id for r in rows_for(engine_results, [info])]
    [row] = checks.blockers(rows_for(engine_results, problem="Travel is below zero in Mar 2027."))
    assert (row.id, row.status, row.text) == ("complete", "fail", "Travel is below zero in Mar 2027.")


def test_an_adjustment_below_zero_in_any_scenario_fails(engine_results):
    history, _, settings = engine_results
    account = next(a for a in history.dims.accounts if a.kind != "rev" and a.kind != "pay")
    big = Adjustment(id=1, acc=account.code, months=[2], type="decrease", amount=1e9, comment="too much")
    results = calculate_all(history, drivers("defaults"), [big], settings)
    rows = checks.build(history, results, "base", [], [big], [])
    failed = {r.id for r in checks.blockers(rows)}
    assert failed == {f"neg-{sid}-{account.code}" for sid in results}
    assert all(account.name in r.text and r.target["page"] == "adjust" for r in checks.blockers(rows))


# ----------------------------------------------------------------------------- on a database

pyodbc = pytest.importorskip("pyodbc")


@pytest.fixture(scope="module")
def publish_db():
    from app import context, db, settings

    settings.load_env()
    if not os.environ.get("FINANCEHUB_CONN"):
        pytest.skip("FINANCEHUB_CONN is not set")
    import baseline_job
    import build_seed_db
    from test_baseline_job_db import as_role_jobs
    from test_baselinelib import Fake

    try:
        conn_string = build_seed_db.ensure(DB, rebuild=True)
    except Exception as exc:  # pragma: no cover - depends on the machine
        pytest.skip(f"cannot build {DB}: {exc}")
    with contextlib.closing(pyodbc.connect(conn_string, autocommit=False)) as conn:
        conn.cursor().execute("SET LOCK_TIMEOUT 30000")
        with as_role_jobs(conn):
            baseline_job.run(conn, Fake())
    patch = pytest.MonkeyPatch()
    patch.setenv("FINANCEHUB_CONN", conn_string)
    db.close_pool()
    context.reset()
    yield conn_string
    db.close_pool()
    context.reset()
    patch.undo()
    build_seed_db.drop_database(DB)


class Visitor:
    """One browser: a session, its own network address and the calls the pages make."""

    def __init__(self, ip: str | None = None):
        self.ip = ip or fake_ip()
        self.client = client()
        self.token = start(self.client, self.ip).json()["sessionToken"]
        self.headers = {"Authorization": f"Bearer {self.token}", "X-Forwarded-For": self.ip}

    def call(self, method: str, path: str, status: int = 200, **kwargs):
        r = self.client.request(method, f"{API}{path}", headers=self.headers, **kwargs)
        assert r.status_code == status, (path, r.status_code, r.text)
        return r.json()

    def draft(self) -> dict:
        return self.call("GET", "/drafts/current")

    def save(self, status: int = 200, **changes) -> dict:
        state = self.draft()
        for key in ("exists", "versionName", "updatedAt", "versionId", "status", "publishedName", "hasPublished"):
            state.pop(key)
        state.update(changes)
        return self.call("PUT", "/drafts/current", status, json=state)

    def check(self, scenario: str = "base") -> dict:
        return self.call("GET", f"/publish?scenario={scenario}")

    def comment_everything(self, scenario: str = "base") -> None:
        acks = self.draft()["acknowledgements"]
        for row in self.check(scenario)["checks"]:
            if row["blocks"]:
                assert row["noteId"], row
                acks.append({"noteId": row["noteId"], "text": row["text"], "comment": "Reviewed and accepted"})
        self.save(acknowledgements=acks)

    def totals(self, scenario: str = "base") -> dict:
        """What the page shows, from the same endpoint the page uses."""
        d = self.draft()
        keys = ("drivers", "overrides", "custom", "adjustments", "methods")
        shown = self.call("POST", "/calculate", json={"selected": scenario, **{k: d[k] for k in keys}})
        kpis = next(s for s in shown["scenarios"] if s["id"] == scenario)["kpis"]
        return {"revenue": kpis["revenue"], "ebitda": kpis["ebitda"], "closingArr": kpis["arrEnd"], "closingCash": kpis["cashEnd"]}

    def approve(self, scenario: str = "base") -> int:
        if not self.draft()["exists"]:
            self.save()
        self.comment_everything(scenario)
        version = self.draft()["versionId"]
        self.call("POST", f"/versions/{version}/submit", json={"scenario": scenario})
        self.call("POST", f"/versions/{version}/approve", json={"scenario": scenario})
        return version

    def publish(self, version: int, status: int = 200, scenario: str = "base", **changes) -> dict:
        body = {"scenario": scenario, "name": "Test plan", "comment": "", "nickname": "", "totals": self.totals(scenario), **changes}
        return self.call("POST", f"/versions/{version}/publish", status, json=body)


@pytest.fixture
def visitor(publish_db, fake_turnstile):  # noqa: F811
    return Visitor


def sql(query: str, *params) -> list[tuple]:
    from app import db

    with db.connection() as conn:
        return [tuple(r) for r in conn.cursor().execute(query, *params).fetchall()]


def written() -> tuple:
    return sql(
        "SELECT (SELECT COUNT(*) FROM [plan].PublishedFinancials), (SELECT COUNT(*) FROM [plan].PublishedCashFlow), "
        "(SELECT COUNT(*) FROM [plan].ForecastVersion WHERE [Status] = N'Published'), "
        "(SELECT ISNULL(SUM(RequestCount), 0) FROM app.RateLimit WHERE RateLimitKey = N'pub-all')"
    )[0]


@pytest.mark.db
def test_checks_block_submit_until_commented_and_the_workflow_keeps_its_order(visitor):
    v = visitor()
    v.save()
    page = v.check()
    version = page["versionId"]
    assert page["status"] == "Draft" and not page["ready"] and page["publishesLeft"] == 3 == page["publishesPerDay"]
    assert any(c["status"] == "warning" and c["blocks"] for c in page["checks"])
    assert "needs your comment" in v.call("POST", f"/versions/{version}/submit", 422, json={})["message"]
    assert v.call("POST", f"/versions/{version}/approve", 409, json={})["code"] == "not_submitted"
    assert v.publish(version, 409)["code"] == "not_approved"
    v.comment_everything()
    page = v.call("POST", f"/versions/{version}/submit", json={})
    assert page["status"] == "Submitted" and page["submittedAt"] and page["approvedAt"] is None
    assert v.publish(version, 409)["code"] == "not_approved"
    page = v.call("POST", f"/versions/{version}/approve", json={})
    assert page["status"] == "Approved" and page["approvedAt"]
    assert v.call("POST", f"/versions/{version}/submit", json={})["status"] == "Approved"  # a repeated click changes nothing


@pytest.mark.db
def test_only_a_change_of_the_forecast_sends_it_back_to_draft(visitor):
    v = visitor()
    v.approve()
    ui = v.draft()["ui"]
    assert v.save(ui={**ui, "stepsDone": ["publish", "cash"], "selected": "up"})["status"] == "Approved"  # opening pages
    acks = v.draft()["acknowledgements"]
    assert v.save(acknowledgements=[{**acks[0], "comment": "Reworded"}, *acks[1:]])["status"] == "Approved"
    adjustment = {"id": 1, "acc": "4030", "months": [1], "type": "increase", "amount": 1000, "comment": "One more project"}
    assert v.save(adjustments=[adjustment])["status"] == "Draft"
    page = v.check()
    assert page["status"] == "Draft" and page["submittedAt"] is None


@pytest.mark.db
def test_what_is_published_is_what_the_page_showed_and_power_bi_reads(visitor):
    v = visitor()
    v.save(adjustments=[{"id": 1, "acc": "4030", "months": [0, 3], "type": "increase", "amount": 50_000, "comment": "Migration project"}])
    version = v.approve()
    shown = v.totals()
    page = v.publish(version, name="Board case", comment="With the migration project", nickname="Sam")
    out = page["published"]
    assert page["status"] == "Published" and page["publishesLeft"] == 2
    assert out["name"] == f"Board case · v{version}" and out["publishedBy"] == "Sam" and out["visible"] and not out["outdated"]
    assert (out["case"], out["comment"]) == ("Base", "With the migration project")
    for key, value in shown.items():
        assert out[key] == pytest.approx(value, abs=1), key

    key = 1000 + version
    assert sql("SELECT Scenario, IsOfficial, ScenarioType, PublishedBy FROM rpt.Scenario WHERE ScenarioKey = ?", key) == [
        (out["name"], False, "Version", "Sam")
    ]
    d = v.draft()
    calc = v.call("POST", "/calculate", json={k: d[k] for k in ("drivers", "overrides", "custom", "adjustments", "methods")})
    pl = {
        (code, str(month)): float(amount)
        for code, month, amount in sql(
            "SELECT a.AccountCode, x.[Date], SUM(f.Amount) FROM rpt.Financials f JOIN rpt.Account a ON a.AccountKey = f.AccountKey "
            "JOIN rpt.[Date] x ON x.DateKey = f.DateKey WHERE f.ScenarioKey = ? GROUP BY a.AccountCode, x.[Date]",
            key,
        )
    }
    for code, values in calc["detail"]["pl"].items():
        for month, value in zip(calc["months"], values, strict=True):
            assert pl.get((code, month), 0.0) == pytest.approx(value, abs=0.02), (code, month)
    # free cash flow: the app shows it before interest, Power BI with interest; both are given
    kpis = calc["scenarios"][0]["kpis"]
    assert out["fcf"] == pytest.approx(kpis["fcf"], abs=1)
    assert out["fcfWithInterest"] == pytest.approx(kpis["fcf"] + sum(calc["detail"]["cash"]["interest"]), abs=1)
    steps = sql("SELECT DISTINCT Step FROM [plan].PublishedStepValue WHERE VersionId = ? ORDER BY Step", version)
    assert [s for (s,) in steps] == ["DriversOnly", "Final", "Naive", "Statistical"]

    # an answer that got lost: asking again says "published" and writes nothing
    before = written()
    assert v.publish(version)["published"]["name"] == out["name"]
    assert written() == before


@pytest.mark.db
def test_a_published_version_is_read_only_and_new_version_from_starts_the_next(visitor):
    v = visitor()
    d = v.call("GET", "/drivers/default")
    d["regions"][0]["nb"] = d["regions"][0]["nb"] * 1.1
    v.save(drivers=d)
    version = v.approve()
    v.publish(version)
    draft = v.draft()
    assert draft["status"] == "Published" and draft["publishedName"].endswith(f"v{version}")
    assert v.save(409, drivers=None)["code"] == "published_locked"
    assert v.save(ui={**draft["ui"], "selected": "down"})["status"] == "Published"  # looking around is still saved
    assert v.draft()["ui"]["selected"] == "down"

    mine = v.call("POST", "/drafts", json={"source": "mine"})
    assert mine["status"] == "Draft" and mine["versionId"] > version and mine["publishedName"] is None and mine["hasPublished"]
    assert mine["drivers"]["regions"][0]["nb"] == pytest.approx(d["regions"][0]["nb"])
    row = sql("SELECT ParentVersionId, [Status] FROM [plan].ForecastVersion WHERE VersionId = ?", mine["versionId"])
    assert row == [(version, "Draft")]
    assert sql("SELECT [Status] FROM [plan].ForecastVersion WHERE VersionId = ?", version) == [("Published",)]
    assert v.call("POST", "/drafts", json={"source": "defaults"})["drivers"] is None
    official = v.call("POST", "/drafts", json={"source": "official"})
    assert official["status"] == "Draft" and official["versionId"] == mine["versionId"]


@pytest.mark.db
def test_a_wrong_total_or_a_refused_text_writes_nothing(visitor):
    v = visitor()
    version = v.approve()
    before = written()
    totals = v.totals()
    refused = v.publish(version, 409, totals={**totals, "ebitda": totals["ebitda"] + 5})
    assert refused["code"] == "totals_differ" and "EBITDA" in refused["message"] and "Nothing was published" in refused["message"]
    for changes, why in (
        ({"name": ""}, "Give the version a name"),
        ({"name": "x" * 30}, "at most"),
        ({"name": "Official plan"}, "monthly forecast"),
        ({"comment": "see www.example"}, "link"),
        ({"nickname": "me@example"}, "no @"),
    ):
        assert why in v.publish(version, 422, **changes)["message"], changes
    assert written() == before
    assert v.check()["status"] == "Approved"
    assert sql("SELECT VersionName, Comment FROM [plan].ForecastVersion WHERE VersionId = ?", version)[0][1] is None


@pytest.mark.db
def test_the_fourth_publish_of_a_day_is_refused(visitor):
    v = visitor()
    for left in (2, 1, 0):
        version = v.approve()
        assert v.publish(version)["publishesLeft"] == left
        v.call("POST", "/drafts", json={"source": "mine"})
    version = v.approve()
    before = written()
    refused = v.publish(version, 429)
    assert refused["code"] == "publish_limit" and "3 versions today" in refused["message"]
    assert written() == before
    assert v.check()["publishesLeft"] == 0  # a reload keeps the session, so it keeps the count


@pytest.mark.db
def test_a_new_session_does_not_escape_the_network_and_total_limits(visitor, monkeypatch):
    ip = fake_ip()
    monkeypatch.setenv("LIMIT_PUBLISH_PER_NETWORK_PER_DAY", "1")
    first, second = visitor(ip), visitor(ip)
    first.publish(first.approve())
    version = second.approve()
    before = written()
    assert "Your network" in second.publish(version, 429)["message"]
    assert written() == before
    keys = sql("SELECT RateLimitKey FROM app.RateLimit WHERE RateLimitKey LIKE N'pub-net:%'")
    assert keys and all(len(k) == len("pub-net:") + 64 and ip not in k for (k,) in keys)  # a salted hash, never the address
    monkeypatch.setenv("LIMIT_PUBLISH_PER_NETWORK_PER_DAY", "100")
    monkeypatch.setenv("LIMIT_PUBLISH_TOTAL_PER_DAY", "1")
    assert "The demo has reached" in second.publish(version, 429)["message"]


@pytest.mark.db
def test_nobody_else_can_act_on_a_version(visitor):
    mine, other = visitor(), visitor()
    version = mine.approve()
    other.save()
    for step in ("submit", "approve"):
        assert other.call("POST", f"/versions/{version}/{step}", 404, json={})["code"] == "not_your_draft"
    assert other.publish(version, 404)["code"] == "not_your_draft"
    assert mine.check()["status"] == "Approved"


@pytest.mark.db
def test_a_custom_scenario_is_published_as_custom(visitor):
    v = visitor()
    d = v.call("GET", "/drivers/default")
    v.save(custom=[{"id": "s1", "name": "Stretch", "drivers": d}])
    version = v.approve("s1")
    assert v.publish(version, scenario="s1")["published"]["case"] == "Custom"


@contextlib.contextmanager
def as_role_forecast(connection):
    name = f"t_forecast_{uuid.uuid4().hex[:6]}"
    cursor = connection.cursor()
    cursor.execute(f"CREATE USER [{name}] WITHOUT LOGIN")
    cursor.execute(f"ALTER ROLE [role_forecast] ADD MEMBER [{name}]")
    connection.commit()
    cursor.execute(f"EXECUTE AS USER = '{name}'")
    try:
        yield
    finally:
        with contextlib.suppress(pyodbc.Error):
            connection.rollback()
        connection.cursor().execute("REVERT")
        cursor.execute(f"ALTER ROLE [role_forecast] DROP MEMBER [{name}]")
        cursor.execute(f"DROP USER [{name}]")
        connection.commit()


@pytest.mark.db
def test_the_apps_own_database_role_can_do_all_of_it_and_nothing_more(publish_db):
    from app import context, drafts, publish_api
    from app.schemas import DraftState, PublishRequest, TotalsIn

    ctx = context.load()
    session = str(uuid.uuid4())
    with contextlib.closing(pyodbc.connect(publish_db, autocommit=False)) as conn:
        with as_role_forecast(conn):
            drafts.save(conn, session, ctx, DraftState())
            version = drafts.current(conn, session).version_id
            acks = [
                AckIn(noteId=c.noteId, text=c.text[:400], comment="Accepted")
                for c in publish_api.view(conn, session, ctx, "base").checks
                if c.blocks
            ]
            drafts.save(conn, session, ctx, DraftState(acknowledgements=acks))
            publish_api.submit(conn, session, ctx, version, "base")
            publish_api.approve(conn, session, ctx, version, "base")
            final = publish_api._evaluate(ctx, drafts.load(conn, session, ctx), "base")[0]["base"]
            totals = TotalsIn(
                revenue=sum(final.revenue),
                ebitda=sum(final.ebitda),
                closingArr=final.operating.bridge["close"][-1],
                closingCash=final.cash.close[-1],
            )
            page = publish_api.publish(conn, session, ctx, version, PublishRequest(name="Role test", totals=totals), "n" * 64)
            conn.commit()
            assert page.status == "Published" and page.published.publishedBy == "Visitor"
            drafts.new_version(conn, session, ctx, "mine")
            conn.commit()
            for statement in (
                "UPDATE [plan].ForecastVersion SET IsOfficial = 1, SessionId = NULL WHERE VersionId = ?",
                "DELETE FROM [plan].ForecastVersion WHERE VersionId = ?",
                "UPDATE [plan].ForecastVersion SET [Status] = N'Draft' WHERE VersionId = ?",
            ):
                with pytest.raises(pyodbc.Error):
                    conn.cursor().execute(statement, version)
                conn.rollback()
