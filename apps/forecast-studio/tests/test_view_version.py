"""Read-only view of a published version (milestone 4.9b): the inputs, the check of the recalculated totals against the stored ones,
the Excel export of a viewed version, and that looking never changes the visitor's own draft."""

from __future__ import annotations

import io
import json

import pytest
from test_publish import Visitor, publish_db, sql  # noqa: F401  (fixture)
from test_sessions import fake_turnstile  # noqa: F401  (fixture)

pytest.importorskip("pyodbc")


@pytest.fixture
def visitor(publish_db, fake_turnstile):  # noqa: F811
    return Visitor


def changed_drivers(v: Visitor) -> dict:
    d = v.call("GET", "/drivers/default")
    d["regions"][0]["nb"] = d["regions"][0]["nb"] * 1.1
    return d


@pytest.fixture
def real_official(visitor):
    """The throw-away database holds sample official versions, whose stored inputs are not today's drivers (the monthly job writes
    real ones). Give the newest one real inputs for the test, and put the old ones back afterwards."""
    from app import db

    v = visitor()
    drivers = json.dumps(v.call("GET", "/drivers/default"))
    with db.connection() as conn:
        cur = conn.cursor()
        version = cur.execute(
            "SELECT TOP (1) VersionId FROM [plan].ForecastVersion WHERE IsOfficial = 1 AND [Status] = N'Published' ORDER BY AsOfDate DESC"
        ).fetchone()[0]
        rows = cur.execute("SELECT ScenarioId, DriversJson FROM [plan].DriverSet WHERE VersionId = ?", version).fetchall()
        old = [tuple(r) for r in rows]
        # the sample rows of a throw-away database; the monthly job's versions have none
        cur.execute("DELETE FROM [plan].Adjustment WHERE VersionId = ?", version)
        cur.execute("UPDATE [plan].DriverSet SET DriversJson = N'{}' WHERE VersionId = ?", version)
        cur.execute("UPDATE [plan].DriverSet SET DriversJson = ? WHERE VersionId = ? AND ScenarioId = N'base'", drivers, version)
    yield v
    with db.connection() as conn:
        for scenario, text in old:
            sql_text = "UPDATE [plan].DriverSet SET DriversJson = ? WHERE VersionId = ? AND ScenarioId = ?"
            conn.cursor().execute(sql_text, text, version, scenario)


@pytest.mark.db
def test_inputs_from_an_older_engine_are_said_plainly_not_shown_wrongly(visitor):
    out = visitor().call("GET", "/view/official", 409)
    assert out["code"] == "view_unavailable" and "earlier version of the engine" in out["message"]


@pytest.mark.db
def test_the_context_says_when_the_last_official_forecast_cannot_be_shown_and_from_which_one_it_can(visitor):
    from app import view_api

    view_api._VIEWABLE.clear()  # remembered per version for the life of the process; the tests change what a version stores
    out = visitor().call("GET", "/context")["lastPublished"]
    assert out["viewable"] is False
    first = visitor().call("GET", "/context")["months"][0]  # the next official forecast starts one month after the draft's first month
    year, month = int(first[:4]), int(first[5:7])
    following = (year + month // 12, month % 12 + 1)
    names = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    assert out["viewableFrom"] == f"FC {names[following[1] - 1]}-{following[0] % 100:02d}"


@pytest.mark.db
def test_the_context_marks_a_last_official_forecast_with_real_inputs_as_viewable(real_official):
    from app import view_api

    view_api._VIEWABLE.clear()
    out = real_official.call("GET", "/context")["lastPublished"]
    assert out["viewable"] is True and out["viewableFrom"] is None
    view_api._VIEWABLE.clear()


@pytest.mark.db
def test_the_last_official_forecast_is_shown_with_its_totals_checked(real_official):
    v = real_official
    out = v.call("GET", "/view/official")
    assert out["target"] == "official" and out["name"].startswith("FC ")
    assert out["draft"]["status"] == "Published" and out["draft"]["ui"]["selected"] == out["scenario"]
    assert out["shown"] is not None and out["note"]
    if out["matches"] is not None:  # made for today's actual months: the four totals are compared with what Power BI reads
        assert out["stored"] is not None
        assert out["matches"] == all(abs(out["shown"][k] - out["stored"][k]) <= 1 for k in out["shown"])
    context = v.call("GET", "/context")
    assert out["name"] == context["lastPublished"]["name"]


@pytest.mark.db
def test_nothing_of_your_own_to_show_before_you_publish_and_a_wrong_target_is_refused(visitor):
    v = visitor()
    assert v.call("GET", "/view/mine", 404)["code"] == "nothing_published"
    assert v.call("GET", "/view/other", 404)["code"] == "no_such_version"


@pytest.mark.db
def test_your_own_published_version_is_shown_as_it_was_published_and_your_draft_stays(visitor):
    v = visitor()
    v.save(drivers=changed_drivers(v))
    published = v.publish(v.approve())
    assert published["status"] == "Published"
    working = v.call("POST", "/drafts", json={"source": "defaults"})
    before = v.draft()

    out = v.call("GET", "/view/mine")
    assert out["target"] == "mine" and out["name"] == published["published"]["name"]
    assert out["draft"]["drivers"]["regions"][0]["nb"] == pytest.approx(changed_drivers(v)["regions"][0]["nb"])
    assert out["matches"] is True and out["stored"] is not None, out["note"]
    assert abs(out["shown"]["revenue"] - published["published"]["revenue"]) <= 1

    assert v.draft() == before and working["drivers"] is None  # looking changed nothing
    assert v.draft()["status"] == "Draft"


@pytest.mark.db
def test_the_excel_export_of_a_viewed_version_is_that_version_labelled_with_its_name(real_official):
    openpyxl = pytest.importorskip("openpyxl")
    v = real_official
    name = v.call("GET", "/view/official")["name"]
    r = v.client.get("/api/forecast/export/pl.xlsx", params={"version": "official", "compare": "budget"}, headers=v.headers)
    assert r.status_code == 200
    book = openpyxl.load_workbook(io.BytesIO(r.content))
    texts = [str(c.value) for sheet in book for row in sheet.iter_rows() for c in row if c.value]
    assert any(name in t for t in texts)
    assert v.client.get("/api/forecast/export/pl.xlsx", params={"version": "mine"}, headers=v.headers).status_code == 404
    assert v.client.get("/api/forecast/export/pl.csv", params={"version": "nope"}, headers=v.headers).status_code == 422


@pytest.mark.db
def test_each_of_your_published_versions_can_be_shown_by_its_number_and_nobody_elses(visitor):
    """4.11b: the Work on menu lists every published version of the visitor and opens the one that was clicked."""
    v = visitor()
    v.save(drivers=changed_drivers(v))
    first = v.publish(v.approve())["published"]
    v.call("POST", "/drafts", json={"source": "defaults"})
    second_drivers = v.call("GET", "/drivers/default")
    second_drivers["regions"][1]["nb"] = second_drivers["regions"][1]["nb"] * 1.2
    v.save(drivers=second_drivers)
    second = v.publish(v.approve())["published"]

    own = [r for r in v.call("GET", "/versions")["versions"] if not r["official"]]
    assert {r["name"] for r in own} == {first["name"], second["name"]} and len(own) == 2
    older = next(r for r in own if r["name"] == first["name"])
    newer = next(r for r in own if r["name"] == second["name"])

    out = v.call("GET", f"/view/{older['id']}")  # the older one, not the newest
    assert out["target"] == "mine" and out["name"] == first["name"]
    assert out["draft"]["drivers"]["regions"][0]["nb"] == pytest.approx(changed_drivers(v)["regions"][0]["nb"])
    assert v.call("GET", "/view/mine")["name"] == second["name"]  # "mine" is still the newest
    assert v.call("GET", f"/view/{newer['id']}")["name"] == second["name"]

    other = visitor()  # a second visitor cannot open it, and an unknown number is refused the same way
    assert other.call("GET", f"/view/{older['id']}", 404)["code"] == "no_such_version"
    assert v.call("GET", "/view/999999999", 404)["code"] == "no_such_version"


def _inputs(out: dict) -> dict:
    return {k: out["draft"][k] for k in ("drivers", "overrides", "custom", "adjustments", "methods")}


@pytest.mark.db
def test_a_viewed_version_shows_the_figures_stored_when_it_was_published_not_a_recalculation(visitor):
    """4.11c: someone who opens "Board case" expects the numbers that were published, even when today's engine would give others.
    The throw-away database has one stored figure moved by EUR 5,000, which no engine would produce."""
    from app import db

    v = visitor()
    v.save(drivers=changed_drivers(v))
    version = v.approve()
    v.publish(version)
    with db.connection() as conn:
        cur = conn.cursor()
        row = cur.execute(
            "SELECT TOP (1) p.DateKey, p.AccountKey, p.RegionKey, p.ProductKey, p.SegmentKey FROM [plan].PublishedFinancials p "
            "JOIN [rpt].[Account] a ON a.AccountKey = p.AccountKey WHERE p.VersionId = ? AND a.AccountGroup = N'Revenue' AND p.Amount > 0 "
            "ORDER BY p.DateKey, p.AccountKey, p.RegionKey, p.ProductKey, p.SegmentKey",
            version,
        ).fetchone()
        cur.execute(
            "UPDATE [plan].PublishedFinancials SET Amount = Amount + 5000 WHERE VersionId = ? AND DateKey = ? AND AccountKey = ? "
            "AND RegionKey = ? AND ProductKey = ? AND SegmentKey = ?",
            version,
            *row,
        )
    out = v.call("GET", "/view/mine")
    assert out["storedKpis"] is not None
    assert out["storedKpis"]["revenue"] == pytest.approx(out["shown"]["revenue"] + 5000, abs=1)  # the stored one, not the recalculated
    # the sign comes before the euro sign
    assert out["matches"] is False and "revenue by −€5,000" in out["note"] and "€-" not in out["note"]

    curves = out["storedSeries"]  # Home's chart and fiscal-year table: the same stored figures, month by month
    assert sum(curves["revenue"]) == pytest.approx(out["storedKpis"]["revenue"], abs=1) and sum(curves["ebitda"]) == pytest.approx(
        out["storedKpis"]["ebitda"], abs=1
    )
    assert curves["arr"][-1] == pytest.approx(out["storedKpis"]["arrEnd"])
    assert curves["cash"][-1] == pytest.approx(out["storedKpis"]["cashEnd"])
    assert len(curves["cogs"]) == len(curves["headcount"]) == 12
    body = {**_inputs(out), "selected": out["scenario"], "compare": "none"}
    recalculated = v.call("POST", "/pl", json=body)
    stored = v.call("POST", "/pl", json={**body, "version": "mine", "versionName": out["name"]})
    revenue = lambda pl: sum(next(r for r in pl["rows"] if r["id"] == "rev")["forecast"])  # noqa: E731
    assert recalculated["storedName"] is None and revenue(recalculated) == pytest.approx(out["shown"]["revenue"], abs=1)
    assert stored["storedName"] == out["name"] and revenue(stored) == pytest.approx(out["storedKpis"]["revenue"], abs=1)
    assert any("as published" in c["madeOf"] for c in stored["cells"].values())
    # another scenario than the one it was published as is not stored, so it is recalculated and says so
    other = "up" if out["scenario"] != "up" else "down"
    assert v.call("POST", "/pl", json={**body, "selected": other, "version": "mine", "versionName": out["name"]})["storedName"] is None
    # the file holds what the screen holds
    r = v.client.get("/api/forecast/export/pl.csv", params={"version": "mine", "compare": "none"}, headers=v.headers)
    assert r.status_code == 200
    line = next(x for x in r.text.splitlines() if x.startswith("Revenue,")).split(",")
    assert float(line[-2]) == pytest.approx(revenue(stored), abs=0.01)  # the total comes before the compared value


def test_a_difference_is_written_with_the_sign_before_the_euro_sign():
    from app.view_api import signed_euro

    assert signed_euro(-624791.4) == "−€624,791" and signed_euro(1234.6) == "+€1,235" and signed_euro(0) == "+€0"
