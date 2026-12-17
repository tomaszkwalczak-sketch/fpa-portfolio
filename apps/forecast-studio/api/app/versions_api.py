"""Version history, Compare and forecast value added (FORECAST_STUDIO.md section 5.8, milestone 4.7). Reads only.

A visitor sees the official versions and their own published ones, never anybody else's: the list is made for the session, and Compare
accepts only an id that is in that list. The figures come from the rpt views, which is what Power BI reads.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from . import accuracy, context, db, drafts, scenarios, series, sessions
from .attention import month_label
from .calc_api import _limit_calculate, _results
from .errors import ApiError, DataUnavailable
from .history import key
from .schemas import AccuracyOut, CalculateRequest, VersionCompareOut, VersionRowOut, VersionsOut

router = APIRouter()

OFFICIAL_SHOWN = 24  # two years of monthly forecasts


def _rows(conn, query: str, *params) -> list[tuple]:
    return [tuple(r) for r in conn.cursor().execute(query, *params).fetchall()]


def _month_of(date_key: int) -> str:
    return month_label(date(date_key // 10000, date_key // 100 % 100, 1))


def _visible(conn, session_id: str) -> list[tuple]:
    """(VersionId, name, as-of, published at, case, official) of what this visitor may see, newest first."""
    found = _rows(
        conn,
        "SELECT VersionId, VersionName, AsOfDate, PublishedAtUtc, ForecastCase, IsOfficial FROM [plan].[ForecastVersion] "
        "WHERE [Status] = N'Published' AND (IsOfficial = 1 OR SessionId = ?) ORDER BY AsOfDate DESC, PublishedAtUtc DESC",
        session_id,
    )
    official = [r for r in found if r[5]][:OFFICIAL_SHOWN]
    return [r for r in found if not r[5] or r in official]


def history(conn, session_id: str) -> VersionsOut:
    found = _visible(conn, session_id)
    if not found:
        return VersionsOut(versions=[])
    keys = [1000 + r[0] for r in found]
    marks = ",".join("?" * len(keys))
    revenue = dict(
        _rows(
            conn,
            "SELECT f.ScenarioKey, SUM(f.Amount) FROM [rpt].[Financials] f JOIN [rpt].[Account] a ON a.AccountKey = f.AccountKey "
            f"WHERE a.IsRevenue = 1 AND f.ScenarioKey IN ({marks}) GROUP BY f.ScenarioKey",
            *keys,
        )
    )
    flows: dict[int, list[tuple]] = {}
    for scenario_key, date_key, ebitda, closing in _rows(
        conn,
        f"SELECT ScenarioKey, DateKey, EBITDA, ClosingCash FROM [rpt].[CashFlow] WHERE ScenarioKey IN ({marks}) ORDER BY DateKey",
        *keys,
    ):
        flows.setdefault(scenario_key, []).append((date_key, ebitda, closing))
    arr: dict[int, float] = {}
    for scenario_key, _, value in _rows(
        conn,
        "SELECT ScenarioKey, DateKey, SUM(ClosingARR) FROM [rpt].[RecurringRevenue] "
        f"WHERE ScenarioKey IN ({marks}) GROUP BY ScenarioKey, DateKey ORDER BY DateKey",
        *keys,
    ):
        arr[scenario_key] = float(value)  # the last month wins: the rows come oldest first

    out = []
    for version_id, name, as_of, published, case, official in found:
        scenario_key = 1000 + version_id
        months = flows.get(scenario_key, [])
        out.append(
            VersionRowOut(
                id=version_id,
                name=name,
                official=bool(official),
                asOf=as_of.isoformat(),
                months=f"{_month_of(months[0][0])} – {_month_of(months[-1][0])}" if months else "–",
                publishedAt=published.isoformat() + "Z" if published else None,
                case=case,
                revenue=float(revenue[scenario_key]) if scenario_key in revenue else None,
                ebitda=float(sum(m[1] for m in months)) if months else None,
                closingArr=arr.get(scenario_key),
                closingCash=float(months[-1][2]) if months else None,
            )
        )
    return VersionsOut(versions=out)


def compare(conn, session_id: str, ctx: context.Context, version_id: int, scenario: str | None) -> VersionCompareOut:
    """The stored draft next to a version, over the months both forecast."""
    if not any(r[0] == version_id for r in _visible(conn, session_id)):
        raise ApiError(404, "no_such_version", "That version is not in your list any more. Please reload the page.")
    state = drafts.load(conn, session_id, ctx)
    body = CalculateRequest(
        drivers=state.drivers,
        overrides=state.overrides,
        custom=state.custom,
        adjustments=state.adjustments,
        methods=state.methods,
    )
    results = _results(ctx, body, body.adjustments)
    chosen = scenario or state.ui.selected
    chosen = chosen if chosen in results else "base"
    mine = scenarios.scenario_source(results[chosen])
    mine.name = f"Your forecast · {results[chosen].name}"
    positions = {key(d): i for i, d in enumerate(ctx.actuals.forecast_months)}
    stored = series.load_version(conn, ctx.actuals, positions, "", 1000 + version_id)
    if stored is None:
        raise ApiError(404, "no_such_version", "That version is not in your list any more. Please reload the page.")
    theirs = scenarios.version_source(stored)

    history_state = ctx.history
    shared = [m for m in mine.covered(history_state.dims) if m in set(theirs.covered(history_state.dims))]
    view = None
    difference: list[float | None] = []
    if shared:
        view_id = "next12" if len(shared) == 12 else "budgetMonths"  # the table's own two labels
        view = scenarios.compare_view(view_id, shared, [mine, theirs], history_state, ctx.settings.covenants)
        difference = [None if r.values[0] is None or r.values[1] is None else r.values[0] - r.values[1] for r in view.rows]
    return VersionCompareOut(
        id=version_id, name=stored.name, scenario=chosen, scenarioName=results[chosen].name, view=view, difference=difference
    )


def value_added(conn) -> AccuracyOut:
    rows = [
        accuracy.Row(int(r[0]), r[1], r[2], int(r[3]), (float(r[4]), float(r[5]), float(r[6]), float(r[7])), float(r[8]))
        for r in _rows(
            conn,
            "SELECT a.ScenarioKey - 1000, s.AsOfDate, a.Metric, a.DateKey, a.NaiveValue, a.StatisticalValue, a.DriversOnlyValue, "
            "a.ForecastValue, a.ActualValue FROM [rpt].[ForecastAccuracy] a JOIN [rpt].[Scenario] s ON s.ScenarioKey = a.ScenarioKey",
        )
        if None not in r
    ]
    version_id = accuracy.scored_version(rows)
    if version_id is None:
        return AccuracyOut(version=None, months=None, monthsScored=0, sampleEngine=False, metrics=[])
    name, engine = _rows(conn, "SELECT VersionName, EngineVersion FROM [plan].[ForecastVersion] WHERE VersionId = ?", version_id)[0]
    months = accuracy.months_of(rows, version_id)
    mine = [r for r in rows if r.version_id == version_id]
    metrics = [m for m in (accuracy.metric(mine, metric_name, word) for metric_name, word in accuracy.METRICS) if m]
    return AccuracyOut(
        version=name,
        months=f"{_month_of(months[0])} – {_month_of(months[-1])}",
        monthsScored=len(months),
        sampleEngine=str(engine or "").startswith("sample"),
        metrics=metrics,
    )


def _run(action):
    try:
        with db.connection() as conn:
            return action(conn)
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc


@router.get("/versions", response_model=VersionsOut)
def get_versions(session_id: str = Depends(sessions.require)) -> VersionsOut:
    _limit_calculate(session_id)
    return _run(lambda conn: history(conn, session_id))


@router.get("/versions/{version_id}", response_model=VersionCompareOut)
def get_version(version_id: int, scenario: str | None = None, session_id: str = Depends(sessions.require)) -> VersionCompareOut:
    _limit_calculate(session_id)
    ctx = context.get()
    return _run(lambda conn: compare(conn, session_id, ctx, version_id, scenario[:10] if scenario else None))


@router.get("/accuracy", response_model=AccuracyOut)
def get_accuracy(session_id: str = Depends(sessions.require)) -> AccuracyOut:
    _limit_calculate(session_id)
    return _run(value_added)
