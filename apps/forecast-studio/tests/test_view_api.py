"""The 4.1b endpoints on the real database: /context, /drafts/current, /pl, the P&L export, and `attention` in /calculate.

Every test uses a session of its own (fixtures of test_sessions.py). Drafts written here are removed afterwards where the test login
may delete them (the local database owner); under the app's own role there is no DELETE right and the 30-day cleanup does it.
"""

from __future__ import annotations

import io

import pytest
from openpyxl import load_workbook
from test_sessions import client, fake_ip, fake_turnstile, start, tidy  # noqa: F401  (fixtures)

from app import context, sessions


@pytest.fixture()
def session(fake_turnstile, tidy):  # noqa: F811
    """A session plus clean-up of the draft rows the test leaves behind (best effort)."""
    from app import db

    c = client()
    ip = fake_ip()
    tidy["keys"].append(f"session:{sessions.ip_hash(ip)}")
    r = start(c, ip, tidy_made=tidy)
    assert r.status_code == 200
    token = r.json()["sessionToken"]
    tidy["keys"] += [f"calc:{token}", f"draft:{token}", f"export:{token}"]
    yield c, {"Authorization": f"Bearer {token}"}, token
    with db.connect() as conn:
        cur = conn.cursor()
        for sql in (
            "DELETE FROM [plan].[Acknowledgement] WHERE VersionId IN (SELECT VersionId FROM [plan].[ForecastVersion] WHERE SessionId = ?)",
            "DELETE FROM [plan].[Adjustment] WHERE VersionId IN (SELECT VersionId FROM [plan].[ForecastVersion] WHERE SessionId = ?)",
            "DELETE FROM [plan].[DriverSet] WHERE VersionId IN (SELECT VersionId FROM [plan].[ForecastVersion] WHERE SessionId = ?)",
            "DELETE FROM [plan].[ForecastVersion] WHERE SessionId = ? AND IsOfficial = 0",
        ):
            try:
                cur.execute(sql, token)
                conn.commit()
            except Exception:  # the app's own role has no DELETE right here
                conn.rollback()


def adjustment(**kw) -> dict:
    data = {"id": 7, "acc": "6040", "months": [2, 3], "type": "decrease", "unit": "pct", "amount": 10, "comment": "test"}
    data.update(kw)
    return data


# ----------------------------------------------------------------------------- GET /context


@pytest.mark.db
def test_context_needs_a_session(fake_turnstile):  # noqa: F811
    assert client().get("/api/forecast/context").status_code == 401


@pytest.mark.db
def test_context_carries_the_numbers_the_pages_draw(session):
    from app import db

    c, headers, _ = session
    r = c.get("/api/forecast/context", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    ctx = context.get()
    assert body["asOf"] == ctx.history.as_of.isoformat() and len(body["months"]) == 12 and len(body["histMonths"]) == 12
    assert body["draftName"].startswith("FC ") and len(body["draftName"]) <= 30
    assert body["draftLabel"] == "Your draft"  # the pages call the draft this; "FC ..." is its stored name
    assert body["refreshTimes"] and all(len(t) == 5 for t in body["refreshTimes"])
    actual = body["actual"]
    assert len(actual["series"]["revenue"]) == 12 and len(actual["subscriptionByProduct"]) == len(body["dims"]["products"])
    # the last actual month's revenue equals the sum of the revenue accounts in the database
    last = ctx.history.as_of
    codes = list(ctx.history.dims.revenue_accounts)
    marks = ", ".join("?" for _ in codes)
    with db.connection() as conn:
        direct = (
            conn.cursor()
            .execute(
                "SELECT SUM(f.Amount) FROM [demo].[Financials] f JOIN [demo].[Account] x ON x.AccountKey = f.AccountKey "
                f"WHERE f.ScenarioKey = 1 AND x.AccountCode IN ({marks}) AND f.DateKey = ?",
                *codes,
                int(last.strftime("%Y%m%d")),
            )
            .fetchone()[0]
        )
    assert actual["series"]["revenue"][-1] == pytest.approx(float(direct), rel=1e-9)
    # the budget has 24 months, and months it does not cover are null, never zero
    budget = body["budget"]
    assert len(budget["series"]["revenue"]) == 24 and len(budget["headcount"]) == 24
    assert budget["series"]["revenue"][0] is not None
    assert all(len(v) == 24 for v in budget["pl"].values())
    lp = body["lastPublished"]
    if lp is not None:
        assert len(lp["series"]["revenue"]) == 12 and isinstance(lp["aligned"], bool)


# ----------------------------------------------------------------------------- /drafts/current


@pytest.mark.db
def test_a_draft_round_trips_with_drivers_adjustments_acknowledgements_and_page_state(session):
    c, headers, _ = session
    first = c.get("/api/forecast/drafts/current", headers=headers).json()
    assert first["exists"] is False and first["updatedAt"] is None and first["adjustments"] == []
    drivers = c.get("/api/forecast/drivers/default", headers=headers).json()
    drivers["regions"][0]["nb"] *= 2
    drivers["regions"][0]["note"] = "Two new reps"
    state = {
        "drivers": drivers,
        "adjustments": [adjustment(id=3), adjustment(id=9, acc="6220", months=[5], type="increase", unit="eur", amount=1500)],
        "acknowledgements": [{"noteId": "act-EMEA", "text": "EMEA missed", "comment": "Deal slipped to next month"}],
        "ui": {"selected": "down", "stepsDone": ["home", "pl"], "bannerDismissed": True},
    }
    put = c.put("/api/forecast/drafts/current", json=state, headers=headers)
    assert put.status_code == 200, put.text
    assert put.json()["versionName"].startswith("FC ")
    back = c.get("/api/forecast/drafts/current", headers=headers).json()
    assert back["exists"] is True and back["updatedAt"]
    assert back["drivers"]["regions"][0]["nb"] == pytest.approx(drivers["regions"][0]["nb"])
    assert back["drivers"]["regions"][0]["note"] == "Two new reps"
    assert [a["acc"] for a in back["adjustments"]] == ["6040", "6220"]
    assert [a["id"] for a in back["adjustments"]] == [1, 2]  # client ids are renumbered 1..n
    assert back["adjustments"][1]["amount"] == 1500 and back["adjustments"][0]["months"] == [2, 3]
    assert back["acknowledgements"][0]["comment"] == "Deal slipped to next month"
    assert back["ui"] == {"selected": "down", "stepsDone": ["home", "pl"], "bannerDismissed": True, "moved": [], "fromSaved": None}
    assert back["custom"] == [] and back["overrides"] == {}  # the page-state row never shows up as a scenario


@pytest.mark.db
def test_saving_again_updates_the_same_draft_and_removing_things_removes_them(session):
    from app import db

    c, headers, token = session
    drivers = c.get("/api/forecast/drivers/default", headers=headers).json()
    up = dict(drivers)
    state = {"drivers": drivers, "overrides": {"up": up}, "adjustments": [adjustment()]}
    assert c.put("/api/forecast/drafts/current", json=state, headers=headers).status_code == 200
    assert c.get("/api/forecast/drafts/current", headers=headers).json()["overrides"].keys() == {"up"}
    assert c.put("/api/forecast/drafts/current", json={"drivers": drivers}, headers=headers).status_code == 200
    back = c.get("/api/forecast/drafts/current", headers=headers).json()
    assert back["overrides"] == {} and back["adjustments"] == [] and back["acknowledgements"] == []
    with db.connection() as conn:
        n = (
            conn.cursor()
            .execute("SELECT COUNT(*) FROM [plan].[ForecastVersion] WHERE SessionId = ? AND [Status] = N'Draft'", token)
            .fetchone()[0]
        )
    assert n == 1  # one draft per session, however often it is saved


@pytest.mark.db
def test_a_reset_returns_the_draft_to_the_starting_point(session):
    c, headers, _ = session
    drivers = c.get("/api/forecast/drivers/default", headers=headers).json()
    drivers["regions"][1]["note"] = "changed"
    c.put("/api/forecast/drafts/current", json={"drivers": drivers, "adjustments": [adjustment()]}, headers=headers)
    assert c.delete("/api/forecast/drafts/current", headers=headers).status_code == 200
    back = c.get("/api/forecast/drafts/current", headers=headers).json()
    assert back["drivers"] is None and back["adjustments"] == [] and back["ui"]["selected"] == "base"


@pytest.mark.db
def test_drafts_of_two_sessions_do_not_see_each_other(session, fake_turnstile, tidy):  # noqa: F811
    c, headers, _ = session
    c.put("/api/forecast/drafts/current", json={"adjustments": [adjustment()]}, headers=headers)
    other = start(client(), fake_ip(), tidy_made=tidy)
    other_headers = {"Authorization": f"Bearer {other.json()['sessionToken']}"}
    assert client().get("/api/forecast/drafts/current", headers=other_headers).json()["exists"] is False
    assert len(c.get("/api/forecast/drafts/current", headers=headers).json()["adjustments"]) == 1


@pytest.mark.db
def test_a_draft_is_refused_without_a_session_or_with_bad_content(session, fake_turnstile):  # noqa: F811
    c, headers, _ = session
    assert c.get("/api/forecast/drafts/current").status_code == 401
    assert c.put("/api/forecast/drafts/current", json={}).status_code == 401
    ack = {"noteId": "x", "text": "t", "comment": "   "}
    r = c.put("/api/forecast/drafts/current", json={"acknowledgements": [ack]}, headers=headers)
    assert r.status_code == 422
    r = c.put("/api/forecast/drafts/current", json={"unknown": 1}, headers=headers)
    assert r.status_code == 422
    r = c.put("/api/forecast/drafts/current", json={"adjustments": [adjustment(type="shift", target=40, months=[1])]}, headers=headers)
    assert r.status_code == 422 and r.json()["code"] == "invalid_input"


@pytest.mark.db
def test_the_draft_save_is_rate_limited(session, monkeypatch):
    monkeypatch.setenv("LIMIT_DRAFT_PER_MINUTE", "2")
    c, headers, _ = session
    codes = [c.put("/api/forecast/drafts/current", json={}, headers=headers).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


# ----------------------------------------------------------------------------- POST /pl and the export


@pytest.mark.db
def test_pl_against_the_budget_is_one_fiscal_year_and_never_mixes_periods(session):
    """4.11c: the Budget is a fiscal year, so the table is that fiscal year: its actual months, then its forecast months."""
    c, headers, _ = session
    r = c.post("/api/forecast/pl", json={}, headers=headers)  # "Compare with" defaults to the Budget
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [row["id"] for row in body["rows"]]
    assert {"gp", "gm", "opex", "eb", "ebm"} <= set(ids)
    assert body["mode"] == "fy" and body["scenario"] == "base" and body["notice"] is None
    first_forecast = body["months"][0]  # Dec 26 on the test data
    fy_end = int(first_forecast[:4]) + (1 if int(first_forecast[5:7]) >= 10 else 0)
    shown = [*body["actualMonths"], *body["months"]]
    assert len(shown) == 12 and shown[0] == f"{fy_end - 1}-10-31" and shown[-1] == f"{fy_end}-09-30"  # Oct to Sep, nothing else
    n_actual, n_forecast = len(body["actualMonths"]), len(body["months"])
    assert body["periodLine"] == (
        f"Fiscal year FY{fy_end % 100:02d}: {n_actual} actual + {n_forecast} forecast months vs {body['compareName']}"
    )
    assert body["compareName"].endswith(f"FY{fy_end % 100:02d}") and body["totalLabel"] == f"Outlook FY{fy_end % 100:02d}"
    assert body["compareMonths"] == list(range(n_forecast))  # the Budget has every month of its year: no "10 of 12"
    for row in body["rows"]:
        assert len(row["actual"]) == n_actual and len(row["forecast"]) == n_forecast
        if row["id"].startswith("p") and row["id"][1:].isdigit():  # the Budget has no split by product
            assert row["compare"] is None
            continue
        assert row["compare"] is not None and len(row["compare"]) == n_forecast and len(row["compareActual"]) == n_actual
        assert None not in row["compare"] and None not in row["compareActual"]
    rev = next(row for row in body["rows"] if row["id"] == "rev")
    assert sum(rev["compare"]) + sum(rev["compareActual"]) > 0
    assert body["cells"] and all(cell["madeOf"] for cell in body["cells"].values())
    assert all(int(key.rsplit("|", 1)[1]) < n_forecast for key in body["cells"])  # only the months that are in the table


@pytest.mark.db
def test_pl_against_anything_else_is_the_next_twelve_months(session):
    c, headers, _ = session
    for compare in ("none", "up", "published"):
        body = c.post("/api/forecast/pl", json={"compare": compare}, headers=headers).json()
        assert body["mode"] == "next12" and len(body["months"]) == 12 and len(body["actualMonths"]) == 12, compare
        assert body["totalLabel"] == "Forecast 12m" and body["periodLine"].startswith("Next 12 months "), compare
        rev = next(row for row in body["rows"] if row["id"] == "rev")
        assert len(rev["actual"]) == len(rev["forecast"]) == 12 and rev["compareActual"] is None
        if compare == "none":
            assert body["compareName"] is None and body["periodLine"].count(" vs ") == 0
        else:
            assert body["periodLine"].endswith(f" vs {body['compareName']}")


@pytest.mark.db
def test_pl_compare_choices_and_the_cost_type_view(session):
    c, headers, _ = session
    none = c.post("/api/forecast/pl", json={"compare": "none"}, headers=headers).json()
    assert none["compareName"] is None and all(row["compare"] is None for row in none["rows"])
    other = c.post("/api/forecast/pl", json={"compare": "up"}, headers=headers).json()
    assert other["compareName"] and other["compareMonths"] == list(range(12))
    typed = c.post("/api/forecast/pl", json={"view": "type"}, headers=headers).json()
    assert {"pay", "np", "tc"} <= {row["id"] for row in typed["rows"]}
    assert c.post("/api/forecast/pl", json={"compare": "nonsense"}, headers=headers).status_code in (404, 422)
    assert c.post("/api/forecast/pl", json={"view": "x"}, headers=headers).status_code == 422
    assert client().post("/api/forecast/pl", json={}).status_code == 401


@pytest.mark.db
def test_the_scenario_a_visitor_selects_changes_the_forecast_side(session):
    c, headers, _ = session
    base = c.post("/api/forecast/pl", json={"selected": "base", "compare": "none"}, headers=headers).json()
    down = c.post("/api/forecast/pl", json={"selected": "down", "compare": "none"}, headers=headers).json()
    pick = lambda b: next(row for row in b["rows"] if row["id"] == "rev")  # noqa: E731
    assert pick(down)["actual"] == pick(base)["actual"]
    assert sum(pick(down)["forecast"]) < sum(pick(base)["forecast"])


@pytest.mark.db
def test_the_excel_export_equals_the_screen_for_the_saved_draft(session):
    c, headers, _ = session
    state = {"adjustments": [adjustment()], "ui": {"selected": "down"}}
    assert c.put("/api/forecast/drafts/current", json=state, headers=headers).status_code == 200
    body = {"selected": "down", "adjustments": [adjustment(id=1)], "compare": "none"}
    screen = c.post("/api/forecast/pl", json=body, headers=headers).json()
    r = c.get("/api/forecast/export/pl.xlsx", params={"scenario": "down", "fold": "A,F2", "compare": "none"}, headers=headers)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "attachment" in r.headers["content-disposition"] and r.headers["cache-control"] == "no-store"
    wb = load_workbook(io.BytesIO(r.content))
    assert {"P&L", "Notes"} <= set(wb.sheetnames)
    ws = wb["P&L"]
    labels = [ws.cell(row=i, column=1).value for i in range(1, ws.max_row + 1)]
    assert "Revenue" in labels
    row = next(i for i in range(1, ws.max_row + 1) if ws.cell(row=i, column=1).value == "Revenue")
    values = [ws.cell(row=row, column=col).value for col in range(2, ws.max_column + 1)]
    expected = next(r_ for r_ in screen["rows"] if r_["id"] == "rev")
    numbers = [v for v in values if isinstance(v, (int, float))]
    for month in range(12):  # every month of both sides is in the sheet, with the same number as on the screen
        assert any(v == pytest.approx(expected["forecast"][month], rel=1e-9) for v in numbers)
        assert any(v == pytest.approx(expected["actual"][month], rel=1e-9) for v in numbers)
    notes = " ".join(str(c_.value) for r_ in wb["Notes"].iter_rows() for c_ in r_ if c_.value)
    assert "synthetic" in notes.lower() and "Downside" in notes


@pytest.mark.db
def test_the_csv_export_and_the_export_limit(session, monkeypatch):
    monkeypatch.setenv("LIMIT_EXPORT_PER_MINUTE", "2")
    c, headers, _ = session
    r = c.get("/api/forecast/export/pl.csv", headers=headers)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.text.splitlines()[0].startswith("Line") or "Revenue" in r.text
    assert c.get("/api/forecast/export/pl.csv", headers=headers).status_code == 200
    limited = c.get("/api/forecast/export/pl.csv", headers=headers)
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0
    assert client().get("/api/forecast/export/pl.xlsx").status_code == 401


# ----------------------------------------------------------------------------- /calculate attention


@pytest.mark.db
def test_calculate_returns_the_attention_items_for_the_draft(session):
    c, headers, _ = session
    drivers = c.get("/api/forecast/drivers/default", headers=headers).json()
    quiet = c.post("/api/forecast/calculate", json={}, headers=headers).json()
    assert isinstance(quiet["attention"], list)
    assert all(i["severity"] in ("red", "amber", "info") and i["text"] and "page" in i["target"] for i in quiet["attention"])
    # statistical rules are silent until the baseline job exists (4.2)
    assert not [i for i in quiet["attention"] if i["id"] in ("anomaly", "gap", "fallback")]
    drivers["regions"][1]["churnA"] *= 1.5
    loud = c.post("/api/forecast/calculate", json={"drivers": drivers}, headers=headers).json()
    assert any(i["id"].startswith("drv-1-") and i["severity"] == "amber" for i in loud["attention"])
    drivers["regions"][1]["note"] = "Renewal terms changed"
    commented = c.post("/api/forecast/calculate", json={"drivers": drivers}, headers=headers).json()
    assert not [i for i in commented["attention"] if i["id"].startswith("drv-1-")]
    both = c.post("/api/forecast/calculate", json={"adjustments": [adjustment(id=1), adjustment(id=2, amount=5)]}, headers=headers).json()
    assert any(i["id"].startswith("ov-6040-") for i in both["attention"])
    ranks = [{"red": 0, "amber": 1, "info": 2}[i["severity"]] for i in both["attention"]]
    assert ranks == sorted(ranks)


def test_the_openapi_description_lists_the_new_routes():
    from app.main import app

    paths = app.openapi()["paths"]
    for route in ("context", "drafts/current", "pl", "export/pl.xlsx", "export/pl.csv"):
        assert any(p.endswith(f"/{route}") for p in paths), route
