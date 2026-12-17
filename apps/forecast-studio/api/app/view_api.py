"""Read-only view of a published version (milestone 4.9b): the last official forecast or the visitor's own published version.

The pages show it by calculating its stored inputs with today's engine, exactly as they show a draft. Because that is a recalculation,
the four totals are checked against the figures stored at publish time (the ones Power BI reads); a difference of more than EUR 1, or a
version made for earlier actual months, is said in the view bar instead of showing different numbers silently.
Reads only: nothing here writes, and the visitor's own draft is not touched.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from . import checks, context, db, drafts, series, sessions, versions_api
from .calc_api import _results
from .errors import ApiError, DataUnavailable
from .history import key
from .schemas import CalculateRequest, DraftOut, KpisOut, StoredSeriesOut, ViewOut, ViewTotals

router = APIRouter()

TARGETS = ("official", "mine")  # a number is also a target (4.11b): one of this session's own published versions
_LABELS = (("revenue", "revenue"), ("ebitda", "EBITDA"), ("closingArr", "ARR at the end"), ("closingCash", "cash at the end"))


_VIEWABLE: dict[int, bool] = {}  # a published version never changes, so one look at its inputs is enough for the process


def official_viewable(conn, ctx: context.Context) -> bool:
    """Whether the latest official forecast's inputs can be shown (the sample versions stored inputs the engine cannot read)."""
    try:
        row = _row(conn, "", "official")
    except ApiError:
        return False
    if row.version_id not in _VIEWABLE:
        try:
            drafts.load(conn, "", ctx, row)
            _VIEWABLE[row.version_id] = True
        except ValueError:
            _VIEWABLE[row.version_id] = False
    return _VIEWABLE[row.version_id]


def _row(conn, session_id: str, target: str) -> drafts.Row:
    """The version to show: the latest official forecast, or the newest version this session has published."""
    if target == "official":
        found = (
            conn.cursor()
            .execute(
                "SELECT TOP (1) VersionId, [Status], AsOfDate, VersionName, UpdatedAtUtc FROM [plan].[ForecastVersion] "
                "WHERE IsOfficial = 1 AND [Status] = N'Published' ORDER BY AsOfDate DESC, VersionId DESC"
            )
            .fetchone()
        )
        if found is None:
            raise ApiError(404, "nothing_published", "There is no official forecast to show yet.")
        return drafts.Row(int(found[0]), found[1], found[2], found[3], found[4].isoformat() + "Z")
    if target.isdigit():  # one of the visitor's own published versions, never anybody else's
        found = (
            conn.cursor()
            .execute(
                "SELECT VersionId, [Status], AsOfDate, VersionName, UpdatedAtUtc FROM [plan].[ForecastVersion] "
                "WHERE VersionId = ? AND SessionId = ? AND IsOfficial = 0 AND [Status] IN (N'Published', N'Archived')",
                int(target),
                session_id,
            )
            .fetchone()
        )
        if found is None:
            raise ApiError(404, "no_such_version", "That version is not in your list any more. Please reload the page.")
        return drafts.Row(int(found[0]), found[1], found[2], found[3], found[4].isoformat() + "Z")
    row = drafts.current(conn, session_id, published_only=True)
    if row is None:
        raise ApiError(404, "nothing_published", "You have not published a version yet.")
    return row


def inputs(conn, session_id: str, ctx: context.Context, target: str) -> tuple[drafts.Row, DraftOut]:
    """The version's stored inputs, moved to today's months like any draft."""
    if target not in TARGETS and not target.isdigit():
        raise ApiError(404, "no_such_version", "That version cannot be shown.")
    row = _row(conn, session_id, target)
    try:
        return row, drafts.load(conn, session_id, ctx, row)
    except ValueError as exc:  # inputs stored by an older engine (the sample versions) do not fit today's drivers
        raise ApiError(
            409,
            "view_unavailable",
            f"{row.name} was made by an earlier version of the engine, so its inputs cannot be shown. See it in Publish → History.",
        ) from exc


def signed_euro(amount: float) -> str:
    """"+€624,791" and "−€624,791": the sign comes before the euro sign, and a minus is a real minus."""
    return f"{'−' if amount < 0 else '+'}€{abs(amount):,.0f}"


def stored_series(conn, session_id: str, ctx: context.Context, target: str) -> tuple[series.VersionSeries, str | None] | None:
    """What was stored when the version was published (the figures Power BI reads), on the months of today's window, with the name of
    the scenario it was published as. None when it was made for other months, or does not hold every account for all 12 months."""
    row = _row(conn, session_id, target)
    if row.as_of != ctx.history.as_of:
        return None
    positions = {key(d): i for i, d in enumerate(ctx.actuals.forecast_months)}
    stored = series.load_version(conn, ctx.actuals, positions, "", 1000 + row.version_id)
    if stored is None or not stored.aligned:
        return None
    accounts = [a.code for a in ctx.history.dims.accounts]
    if any(v is None for code in accounts for v in stored.pl.get(code, [None])) or None in stored.cash_close or None in stored.arr_close:
        return None
    stored_row = next((v for v in versions_api.history(conn, session_id).versions if v.id == row.version_id), None)
    return stored, (stored_row.case if stored_row else None)


def stored_kpis(stored: series.VersionSeries, ctx: context.Context) -> KpisOut:
    """The headline numbers of a version as it was published: totals of its stored months and the balance of its last month."""
    dims = ctx.history.dims
    pl = {code: [float(v) for v in values] for code, values in stored.pl.items()}
    rev = sum(sum(pl[c]) for c in dims.revenue_accounts)
    cogs = sum(sum(pl[a.code]) for a in dims.accounts if a.kind != "rev" and a.function == "COGS")
    eb = rev - sum(sum(pl[a.code]) for a in dims.accounts if a.kind != "rev")
    cash = [float(v) for v in stored.cash_close]  # type: ignore[arg-type]
    low = min(range(len(cash)), key=lambda i: cash[i])
    fcf = sum(float(f or 0) - float(i or 0) for f, i in zip(stored.fcf_with_interest, stored.interest, strict=True))  # before interest
    return KpisOut(
        revenue=rev,
        ebitda=eb,
        ebitdaMargin=eb / rev * 100 if rev else 0.0,
        arrEnd=float(stored.arr_close[-1]),  # type: ignore[arg-type]
        lowestCash=cash[low],
        lowestCashMonth=low,
        cashEnd=cash[-1],
        fcf=fcf,
        fcfPctOfEbitda=fcf / eb * 100 if eb else None,
        grossMargin=(rev - cogs) / rev * 100 if rev else 0.0,
        headcountEnd=float(stored.headcount[-1] or 0),
    )


def stored_curves(stored: series.VersionSeries, ctx: context.Context) -> StoredSeriesOut:
    """The stored figures month by month, as Home draws them."""
    dims = ctx.history.dims
    pl = {code: [float(v) for v in values] for code, values in stored.pl.items()}
    revenue = [sum(pl[c][m] for c in dims.revenue_accounts) for m in range(12)]
    costs = [sum(pl[a.code][m] for a in dims.accounts if a.kind != "rev") for m in range(12)]
    return StoredSeriesOut(
        revenue=revenue,
        ebitda=[r - c for r, c in zip(revenue, costs, strict=True)],
        arr=[float(v) for v in stored.arr_close],  # type: ignore[arg-type]
        cash=[float(v) for v in stored.cash_close],  # type: ignore[arg-type]
        cogs=[sum(pl[a.code][m] for a in dims.accounts if a.kind != "rev" and a.function == "COGS") for m in range(12)],
        headcount=[float(v or 0) for v in stored.headcount],
    )


def _totals(final) -> ViewTotals:
    return ViewTotals(
        revenue=sum(final.revenue),
        ebitda=sum(final.ebitda),
        closingArr=final.operating.bridge["close"][-1],
        closingCash=final.cash.close[-1],
    )


def view(conn, session_id: str, ctx: context.Context, target: str) -> ViewOut:
    row, loaded = inputs(conn, session_id, ctx, target)
    stored_row = next((v for v in versions_api.history(conn, session_id).versions if v.id == row.version_id), None)
    body = CalculateRequest(
        drivers=loaded.drivers,
        overrides=loaded.overrides,
        custom=loaded.custom,
        adjustments=loaded.adjustments,
        methods=loaded.methods,
    )
    results = _results(ctx, body, body.adjustments)
    case = stored_row.case if stored_row else None
    scenario = next((sid for sid, r in results.items() if r.name == case), "base")  # published as this scenario
    draft = loaded.model_copy(update={"ui": loaded.ui.model_copy(update={"selected": scenario})})
    shown = _totals(results[scenario])
    name = row.name
    stored = None
    if stored_row and None not in (stored_row.revenue, stored_row.ebitda, stored_row.closingArr, stored_row.closingCash):
        stored = ViewTotals(
            revenue=stored_row.revenue, ebitda=stored_row.ebitda, closingArr=stored_row.closingArr, closingCash=stored_row.closingCash
        )

    matches: bool | None = None
    if row.as_of != ctx.history.as_of:
        note = (
            f"{name} was made when actuals ran to {row.as_of:%b %Y}. The pages show its inputs on today's months, "
            "so the figures differ from the published ones."
        )
    elif stored is None:
        note = f"The published figures of {name} could not be read, so the recalculated ones are not checked."
    else:
        wrong = [
            (label, getattr(shown, key) - getattr(stored, key))
            for key, label in _LABELS
            if not abs(getattr(shown, key) - getattr(stored, key)) <= checks.TOLERANCE_EUR
        ]
        matches = not wrong
        note = (
            "Recalculated with today's engine: revenue, EBITDA, ARR and cash agree with what was published "
            f"(within €{checks.TOLERANCE_EUR:g})."
            if matches
            else "Recalculated with today's engine, these differ from what was published: "
            + ", ".join(f"{label} by {signed_euro(diff)}" for label, diff in wrong)
            + ". Home, the P&L and the cash figures show what was published; the other pages are recalculated."
        )
    fits = stored_series(conn, session_id, ctx, target)
    return ViewOut(
        storedKpis=stored_kpis(fits[0], ctx) if fits else None,
        storedSeries=stored_curves(fits[0], ctx) if fits else None,
        target="mine" if target.isdigit() else target,  # type: ignore[arg-type]
        name=name,
        asOf=row.as_of.isoformat(),
        publishedAt=stored_row.publishedAt if stored_row else None,
        scenario=scenario,
        scenarioName=results[scenario].name,
        draft=draft,
        stored=stored,
        shown=shown,
        matches=matches,
        note=note,
    )


@router.get("/view/{target}", response_model=ViewOut)
def get_view(target: str, session_id: str = Depends(sessions.require)) -> ViewOut:
    ctx = context.get()
    try:
        with db.connection() as conn:
            return view(conn, session_id, ctx, target)
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc
