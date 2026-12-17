"""Saved drafts (milestone 4.9, part A): keep a copy of the draft under a name, list, open and delete it.

Runs on the throw-away database FinanceHub_publish of test_publish.py (the real migrations, so V021 is there) and, for the deploy-order
case, on a second throw-away database that has only the migrations before V021.
"""

from __future__ import annotations

import contextlib
import os
import uuid

import pytest
from test_publish import Visitor, as_role_forecast, publish_db, sql  # noqa: F401  (fixture)
from test_sessions import fake_turnstile  # noqa: F401  (fixture)

from app import drafts

pyodbc = pytest.importorskip("pyodbc")


@pytest.fixture
def visitor(publish_db, fake_turnstile):  # noqa: F811
    return Visitor


def changed_drivers(v: Visitor, factor: float = 1.1) -> dict:
    d = v.call("GET", "/drivers/default")
    d["regions"][0]["nb"] = d["regions"][0]["nb"] * factor
    return d


def run(query: str, *params) -> None:
    from app import db

    with db.connection() as conn:
        conn.cursor().execute(query, *params)


def saved(v: Visitor) -> dict:
    return v.call("GET", "/drafts/saved")


@pytest.mark.db
def test_a_fresh_visitor_has_nothing_to_save_and_nothing_saved(visitor):
    v = visitor()
    out = saved(v)
    assert out["available"] and out["limit"] == 5 and out["drafts"] == [] and out["unsaved"] is False and out["fromSaved"] is None
    v.save()  # a draft with no changes is nothing worth keeping
    assert saved(v)["unsaved"] is False
    v.save(drivers=changed_drivers(v))
    assert saved(v)["unsaved"] is True


@pytest.mark.db
def test_save_lists_newest_first_and_the_name_is_checked_like_a_published_name(visitor):
    v = visitor()
    v.save(drivers=changed_drivers(v))
    first = v.call("POST", "/drafts/saved", json={"name": "  Board   case "})
    assert [d["name"] for d in first["drafts"]] == ["Board case"] and first["unsaved"] is False
    v.save(drivers=changed_drivers(v, 1.2))
    both = v.call("POST", "/drafts/saved", json={"name": "Upside"})
    assert [d["name"] for d in both["drafts"]] == ["Upside", "Board case"] and both["unsaved"] is False

    assert v.call("POST", "/drafts/saved", 422, json={"name": ""})["code"] == "refused_text"
    assert v.call("POST", "/drafts/saved", 422, json={"name": "x" * 31})["code"] == "refused_text"
    assert v.call("POST", "/drafts/saved", 422, json={"name": "mail me@example.com"})["code"] == "refused_text"
    assert v.call("POST", "/drafts/saved", 422, json={"name": "see https://example.com"})["code"] == "refused_text"
    assert len(saved(v)["drafts"]) == 2

    # the saved rows are the visitor's own copies, with their own driver sets
    rows = sql(
        "SELECT SavedName, (SELECT COUNT(*) FROM [plan].DriverSet d WHERE d.VersionId = f.VersionId) FROM [plan].ForecastVersion f "
        "WHERE VersionId IN ({}) ORDER BY SavedName".format(",".join(str(d["id"]) for d in both["drafts"]))
    )
    assert [r[0] for r in rows] == ["Board case", "Upside"] and all(r[1] >= 1 for r in rows)


@pytest.mark.db
def test_a_name_in_use_asks_before_it_replaces_and_the_limit_is_a_setting(visitor):
    v = visitor()
    v.save(drivers=changed_drivers(v))
    first = v.call("POST", "/drafts/saved", json={"name": "Plan"})["drafts"][0]["id"]
    assert v.call("POST", "/drafts/saved", 409, json={"name": "plan"})["code"] == "name_taken"  # case does not matter
    v.save(drivers=changed_drivers(v, 1.3))
    again = v.call("POST", "/drafts/saved", json={"name": "plan", "replace": True})
    assert [d["name"] for d in again["drafts"]] == ["plan"] and again["drafts"][0]["id"] != first
    assert sql("SELECT COUNT(*) FROM [plan].ForecastVersion WHERE VersionId = ?", first) == [(0,)]

    for n in range(2, 6):
        v.call("POST", "/drafts/saved", json={"name": f"Case {n}"})
    assert len(saved(v)["drafts"]) == 5
    assert v.call("POST", "/drafts/saved", 409, json={"name": "One too many"})["code"] == "saved_limit"
    assert v.call("POST", "/drafts/saved", json={"name": "Case 2", "replace": True})  # replacing needs no free place
    run("UPDATE [plan].Setting SET SettingValue = N'6' WHERE SettingKey = N'Draft.MaxSavedPerSession'")
    try:
        assert v.call("POST", "/drafts/saved", json={"name": "Sixth"})["limit"] == 6
    finally:
        run("UPDATE [plan].Setting SET SettingValue = N'5' WHERE SettingKey = N'Draft.MaxSavedPerSession'")


@pytest.mark.db
def test_opening_a_saved_draft_copies_it_and_remembers_where_it_came_from(visitor):
    v = visitor()
    d = changed_drivers(v, 1.25)
    v.save(drivers=d)
    snapshot = v.call("POST", "/drafts/saved", json={"name": "Upside"})["drafts"][0]["id"]
    working = v.call("POST", "/drafts", json={"source": "defaults"})
    assert working["drivers"] is None and saved(v)["unsaved"] is False and saved(v)["fromSaved"] is None

    opened = v.call("POST", "/drafts", json={"source": "saved", "savedId": snapshot})
    assert opened["drivers"]["regions"][0]["nb"] == pytest.approx(d["regions"][0]["nb"])
    assert opened["versionId"] == working["versionId"] and opened["ui"]["fromSaved"] == "Upside"
    assert sql("SELECT SavedName FROM [plan].ForecastVersion WHERE VersionId = ?", snapshot) == [("Upside",)]  # the saved one stays
    after = saved(v)
    assert after["fromSaved"] == "Upside" and after["unsaved"] is False and len(after["drafts"]) == 1

    v.save(drivers=changed_drivers(v, 1.4))  # edited after opening: not saved any more
    assert saved(v)["unsaved"] is True
    # and what was saved is untouched by the edit
    again = v.call("POST", "/drafts", json={"source": "saved", "savedId": snapshot})
    assert again["drivers"]["regions"][0]["nb"] == pytest.approx(d["regions"][0]["nb"])

    assert v.call("POST", "/drafts", 422, json={"source": "saved"})["code"] == "invalid_input"
    assert v.call("POST", "/drafts", 404, json={"source": "saved", "savedId": 999999999})["code"] == "no_such_saved_draft"


@pytest.mark.db
def test_nobody_else_can_open_or_delete_a_saved_draft(visitor):
    owner, stranger = visitor(), visitor()
    owner.save(drivers=changed_drivers(owner))
    snapshot = owner.call("POST", "/drafts/saved", json={"name": "Private"})["drafts"][0]["id"]
    assert stranger.call("POST", "/drafts", 404, json={"source": "saved", "savedId": snapshot})["code"] == "no_such_saved_draft"
    assert stranger.call("DELETE", f"/drafts/saved/{snapshot}", 404)["code"] == "no_such_saved_draft"
    assert saved(stranger)["drafts"] == [] and len(saved(owner)["drafts"]) == 1

    out = owner.call("DELETE", f"/drafts/saved/{snapshot}")
    assert out["drafts"] == []
    assert sql("SELECT COUNT(*) FROM [plan].ForecastVersion WHERE VersionId = ?", snapshot) == [(0,)]
    assert owner.call("DELETE", f"/drafts/saved/{snapshot}", 404)["code"] == "no_such_saved_draft"
    assert owner.draft()["exists"]  # the draft being worked on is not touched


@pytest.mark.db
def test_a_saved_draft_changes_nothing_for_the_draft_the_history_or_publishing(visitor):
    v = visitor()
    v.save(drivers=changed_drivers(v))
    aside = v.call("POST", "/drafts/saved", json={"name": "Aside"})["drafts"][0]["id"]
    draft = v.draft()
    assert draft["status"] == "Draft" and draft["publishedName"] is None  # the working draft is still the newest row without a name
    assert aside not in [x["id"] for x in v.call("GET", "/versions")["versions"]]

    version = v.approve()
    assert version == draft["versionId"]
    v.publish(version)
    assert v.draft()["status"] == "Published"
    assert saved(v)["unsaved"] is False  # a published version is in the history, nothing is lost by replacing the working row
    assert v.call("POST", "/drafts/saved", 409, json={"name": "Nothing new"})["code"] == "nothing_to_save"
    assert [d["name"] for d in saved(v)["drafts"]] == ["Aside"]
    named_and_published = "SELECT COUNT(*) FROM [plan].ForecastVersion WHERE SavedName IS NOT NULL AND [Status] <> N'Draft'"
    assert sql(named_and_published) == [(0,)]


@pytest.mark.db
def test_the_apps_own_database_role_can_save_open_and_delete_and_nothing_more(publish_db):  # noqa: F811
    from app import context, saved_drafts
    from app.schemas import DraftState, SaveDraftRequest

    ctx = context.load()
    session = str(uuid.uuid4())
    drafts.forget_saved_check()
    with contextlib.closing(pyodbc.connect(publish_db, autocommit=False)) as conn:
        with as_role_forecast(conn):
            drafts.save(conn, session, ctx, DraftState())
            out = saved_drafts.save_current(conn, session, ctx, SaveDraftRequest(name="Role test"))
            conn.commit()
            (one,) = out.drafts
            assert one.name == "Role test" and out.limit == 5
            opened = drafts.new_version(conn, session, ctx, "saved", one.id)
            conn.commit()
            assert opened.ui.fromSaved == "Role test"
            for table in ("ForecastVersion", "DriverSet"):
                with pytest.raises(pyodbc.Error):
                    conn.cursor().execute(f"DELETE FROM [plan].{table} WHERE VersionId = ?", one.id)
                conn.rollback()
            with pytest.raises(drafts.ApiError):
                saved_drafts._delete(conn, str(uuid.uuid4()), one.id)  # another session's
            conn.rollback()
            saved_drafts._delete(conn, session, one.id)
            conn.commit()
            assert saved_drafts.listing(conn, session, ctx).drafts == []
            assert conn.cursor().execute("SELECT COUNT(*) FROM [plan].ForecastVersion WHERE VersionId = ?", one.id).fetchone()[0] == 0


# ------------------------------------------------------------------------------------------ the API starts before V021 is applied


@pytest.fixture
def before_v021():
    """A database with every migration except V021, as Azure SQL is for a moment when the API deploy is quicker than the database one."""
    import build_seed_db
    import migrate

    name = "FinanceHub_presaved"
    build_seed_db.drop_database(name)
    build_seed_db.create_database(name)
    conn_string = build_seed_db.conn_string_for(name)
    conn = migrate.connect(conn_string)
    try:
        everything = migrate.discover()
        migrate.apply_pending(conn, [m for m in everything if m.version < 21])
        yield conn, [m for m in everything if m.version == 21]
    finally:
        conn.close()
        build_seed_db.drop_database(name)


@pytest.mark.db
def test_the_api_works_before_v021_is_applied_and_notices_it_afterwards(before_v021):
    import migrate

    conn, v021 = before_v021
    session = "00000000-0000-0000-0000-000000000001"
    drafts.forget_saved_check()
    assert drafts.saved_available(conn) is False
    assert drafts.current(conn, session) is None  # the query does not mention the new column
    assert drafts.current(conn, session, lock=True, published_only=True) is None

    from app import saved_drafts

    out = saved_drafts.listing(conn, session, None)
    assert out.available is False and out.drafts == [] and out.unsaved is False
    with pytest.raises(drafts.ApiError) as refused:
        saved_drafts._require_available(conn)
    assert refused.value.status == 503 and refused.value.code == "saved_unavailable"

    migrate.apply_pending(conn, v021)
    assert drafts.saved_available(conn) is False  # a "no" is remembered for a short while only
    drafts.forget_saved_check()  # (the test does not wait for the 30 seconds)
    assert drafts.saved_available(conn) is True
    assert drafts.current(conn, session) is None
    assert os.environ.get("FINANCEHUB_CONN")  # the fixture never touched the connection the API tests use
