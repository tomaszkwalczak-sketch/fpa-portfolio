"""Version history, Compare and forecast value added (milestone 4.7; FS-46, FS-47).

The first part needs no database: the error measure and its sentence. The second runs on the throw-away database of the publish
tests: who sees which version, that the figures are those of the rpt views, and that nothing is written.
"""

from __future__ import annotations

import contextlib
import uuid
from datetime import date

import pytest
from test_publish import as_role_forecast, publish_db, sql, visitor  # noqa: F401  (fixtures)
from test_sessions import fake_turnstile  # noqa: F401  (fixture)

from app import accuracy

pyodbc = pytest.importorskip("pyodbc")


def row(version_id: int, month: int, forecasts, actual: float, metric: str = "Revenue", as_of=date(2026, 8, 31)):
    return accuracy.Row(version_id, as_of, metric, 20260000 + month * 100 + 28, forecasts, actual)


# ----------------------------------------------------------------------------- the error measure


def test_the_latest_version_with_three_actual_months_is_scored():
    older = [row(1, m, (1, 1, 1, 1), 1, as_of=date(2026, 6, 30)) for m in (7, 8, 9, 10)]
    ready = [row(2, m, (1, 1, 1, 1), 1, as_of=date(2026, 7, 31)) for m in (8, 9, 10)]
    young = [row(3, m, (1, 1, 1, 1), 1, as_of=date(2026, 8, 31)) for m in (9, 10)]
    assert accuracy.scored_version(older + ready + young) == 2
    assert accuracy.months_of(ready, 2) == [20260828, 20260928, 20261028]
    assert accuracy.scored_version(young) is None


def test_the_error_is_the_misses_over_the_actuals_and_the_steps_add_up():
    rows = [row(1, 7, (90, 99, 103, 101), 100), row(1, 8, (330, 303, 297, 297), 300)]
    out = accuracy.metric(rows, "Revenue", "revenue")
    assert [s.wape for s in out.steps] == [10.0, 1.0, 1.5, 1.0]  # (10+30)/400, (1+3)/400, (3+3)/400, (1+3)/400
    assert [s.change for s in out.steps] == [None, -9.0, 0.5, -0.5]
    assert out.steps[0].wape + sum(s.change for s in out.steps[1:]) == pytest.approx(out.steps[-1].wape)
    assert out.summary == (
        "On average the published forecast missed revenue by 1.0%; the naive benchmark missed it by 10.0%. "
        "Step by step: the statistical models cut the miss by 9.0pp, the business drivers raised it by 0.5pp "
        "and the adjustments cut it by 0.5pp."
    )


def test_a_step_that_changes_nothing_says_so_and_no_actuals_gives_nothing():
    out = accuracy.metric([row(1, 7, (110, 105, 105, 105), 100)], "Revenue", "revenue")
    assert "the business drivers changed nothing and the adjustments changed nothing" in out.summary
    assert accuracy.metric([row(1, 7, (1, 1, 1, 1), 0)], "Revenue", "revenue") is None


# ----------------------------------------------------------------------------- on the database


def counts() -> tuple:
    return sql(
        "SELECT (SELECT COUNT(*) FROM [plan].ForecastVersion), (SELECT COUNT(*) FROM [plan].DriverSet), "
        "(SELECT COUNT(*) FROM [plan].Acknowledgement)"
    )[0]


def value(view: dict, row_id: str, column: int):
    return next(r for r in view["rows"] if r["id"] == row_id)["values"][column]


@pytest.mark.db
def test_a_visitor_sees_the_official_versions_and_their_own_only(visitor):  # noqa: F811
    mine, other = visitor(), visitor()
    before = mine.call("GET", "/versions")["versions"]
    assert before and all(v["official"] for v in before)
    version = mine.approve()
    card = mine.publish(version, name="My plan")["published"]

    listed = mine.call("GET", "/versions")["versions"]
    own = [v for v in listed if not v["official"]]
    assert [v["id"] for v in own] == [version] and len(listed) == len(before) + 1
    assert listed[0]["id"] == version  # the newest first
    assert own[0]["name"] == card["name"] and own[0]["case"] == "Base"
    for key in ("revenue", "ebitda", "closingArr", "closingCash"):
        assert own[0][key] == pytest.approx(card[key], abs=0.01), key

    assert all(v["official"] for v in other.call("GET", "/versions")["versions"])
    assert other.call("GET", f"/versions/{version}", 404)["code"] == "no_such_version"
    mine.call("GET", "/versions/999999", 404)


@pytest.mark.db
def test_the_figures_of_an_official_version_are_those_of_the_views(visitor):  # noqa: F811
    for v in visitor().call("GET", "/versions")["versions"]:
        revenue, = sql(
            "SELECT SUM(f.Amount) FROM rpt.Financials f JOIN rpt.Account a ON a.AccountKey = f.AccountKey "
            "WHERE a.IsRevenue = 1 AND f.ScenarioKey = ?",
            1000 + v["id"],
        )[0]
        ebitda, = sql("SELECT SUM(EBITDA) FROM rpt.CashFlow WHERE ScenarioKey = ?", 1000 + v["id"])[0]
        assert v["revenue"] == pytest.approx(float(revenue), abs=0.01)
        assert v["ebitda"] == pytest.approx(float(ebitda), abs=0.01)


@pytest.mark.db
def test_compare_is_over_the_months_both_forecast_and_writes_nothing(visitor):  # noqa: F811
    v = visitor()
    version = v.approve()
    v.publish(version)
    start = counts()

    same = v.call("GET", f"/versions/{version}")  # the version next to the forecast it was made from
    assert same["view"]["label"].startswith("Next 12 months")
    assert [c["id"] for c in same["view"]["columns"]] == ["base", "version"]
    for row_id in ("revenue", "ebitda", "arr", "cash"):
        i = [r["id"] for r in same["view"]["rows"]].index(row_id)
        assert same["difference"][i] == pytest.approx(0, abs=1), row_id

    older = next(x for x in v.call("GET", "/versions")["versions"] if x["name"] == "FC Sep-26")
    out = v.call("GET", f"/versions/{older['id']}?scenario=down")
    view = out["view"]
    assert out["scenarioName"] == "Downside" and view["label"].startswith("Same months for all")
    months = view["columns"][0]["months"]
    assert len(months) == 11 and view["columns"][1]["months"] == months  # as of Sep-26: one month of it is actual now
    revenue = [r["id"] for r in view["rows"]].index("revenue")
    assert out["difference"][revenue] == pytest.approx(value(view, "revenue", 0) - value(view, "revenue", 1))
    keys = sql("SELECT MIN(DateKey), MAX(DateKey) FROM rpt.CashFlow WHERE ScenarioKey = ?", 1000 + older["id"])[0]
    stored, = sql(
        "SELECT SUM(f.Amount) FROM rpt.Financials f JOIN rpt.Account a ON a.AccountKey = f.AccountKey "
        "WHERE a.IsRevenue = 1 AND f.ScenarioKey = ? AND f.DateKey > ? AND f.DateKey <= ?",
        1000 + older["id"],
        *keys,
    )[0]
    assert value(view, "revenue", 1) == pytest.approx(float(stored), abs=0.01)  # all its months but the first
    assert counts() == start


@pytest.mark.db
def test_forecast_value_added_matches_the_accuracy_view(visitor):  # noqa: F811
    out = visitor().call("GET", "/accuracy")
    key, name, months = sql(
        "SELECT TOP (1) a.ScenarioKey, s.VersionName, COUNT(DISTINCT a.DateKey) FROM rpt.ForecastAccuracy a "
        "JOIN rpt.Scenario s ON s.ScenarioKey = a.ScenarioKey GROUP BY a.ScenarioKey, s.VersionName, s.AsOfDate "
        "HAVING COUNT(DISTINCT a.DateKey) >= 3 ORDER BY s.AsOfDate DESC"
    )[0]
    assert (out["version"], out["monthsScored"]) == (name, months) and out["sampleEngine"] is True
    assert [m["metric"] for m in out["metrics"]] == ["Revenue", "EBITDA", "ARR"]
    for m in out["metrics"]:
        expected = sql(
            "SELECT " + ", ".join(
                f"100.0 * SUM(ABS({c} - ActualValue)) / SUM(ABS(ActualValue))"
                for c in ("NaiveValue", "StatisticalValue", "DriversOnlyValue", "ForecastValue")
            ) + " FROM rpt.ForecastAccuracy WHERE ScenarioKey = ? AND Metric = ?",
            key,
            m["metric"],
        )[0]
        assert [s["wape"] for s in m["steps"]] == [pytest.approx(float(e), abs=0.05001) for e in expected], m["metric"]


@pytest.mark.db
def test_the_apps_own_database_role_can_read_all_three(publish_db):  # noqa: F811
    from app import context, versions_api

    ctx = context.load()
    session = str(uuid.uuid4())
    with contextlib.closing(pyodbc.connect(publish_db, autocommit=False)) as conn:
        with as_role_forecast(conn):
            listed = versions_api.history(conn, session).versions
            assert listed
            assert versions_api.compare(conn, session, ctx, listed[0].id, None).view is not None
            assert versions_api.value_added(conn).version
