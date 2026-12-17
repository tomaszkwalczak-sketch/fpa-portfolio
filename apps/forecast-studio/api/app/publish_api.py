"""Submit, approve and publish (FORECAST_STUDIO.md section 5.8, milestone 4.7).

Everything that is published is computed here from the stored draft, never taken from the browser. The browser sends only the four
totals it shows; a difference above EUR 1 stops the publish, and plan.usp_PublishVersion checks the same totals against what it
stores. A publish is one transaction: the version's name, the publish counters and the published rows are all written, or none.
"""

from __future__ import annotations

import json
import logging
import re

import pyodbc
from fastapi import APIRouter, Depends, Request

from engine import calculate

from . import attention, checks, context, db, drafts, payload, sessions, settings, textfilter
from .calc_api import _attention, _limit_calculate, _results
from .errors import ApiError, DataUnavailable
from .pl_api import drivers_of
from .ratelimit import DbLimiter
from .schemas import CalculateRequest, CheckOut, DraftState, PublishedOutcome, PublishOut, PublishRequest, WorkflowRequest

log = logging.getLogger("forecast-api")
router = APIRouter()

CASES = {"base": "Base", "up": "Upside", "down": "Downside"}  # any other scenario is "Custom"
NAME_LENGTH = 30  # plan.ForecastVersion.VersionName
COMMENT_LENGTH = 200
NICKNAME_LENGTH = 20
NO_NICKNAME = "Visitor"
_RESERVED = re.compile(r"\b(official|system)\b", re.IGNORECASE)  # words that would pass a visitor off as the monthly job
TOTALS = (("revenue", "revenue"), ("ebitda", "EBITDA"), ("closingArr", "ARR"), ("closingCash", "cash"))


def suffix_of(version_id: int | None) -> str:
    return f" · v{version_id}" if version_id else ""


def _evaluate(ctx: context.Context, state: DraftState, scenario: str):
    """The draft's results and the checks for one of its scenarios."""
    body = CalculateRequest(
        selected=scenario,
        drivers=state.drivers,
        overrides=state.overrides,
        custom=state.custom,
        adjustments=state.adjustments,
        methods=state.methods,
    )
    results = _results(ctx, body, body.adjustments)
    if scenario not in results:
        raise ApiError(422, "invalid_input", f"There is no scenario called {scenario}.")
    base = state.drivers or ctx.defaults
    items = list(_attention(ctx, results, body, base))
    own = next((c for c in state.custom if c.id == scenario), None)
    if own:
        items += attention.unusual_drivers(own.drivers, ctx.defaults, ctx.history.dims, own.id, own.name)
    drivers_only = calculate(
        ctx.history, drivers_of(scenario, base, state.overrides, state.custom), [], ctx.settings, scenario
    )  # the step "Drivers only" of forecast value added
    problem = None
    try:
        _payload(ctx, results[scenario], drivers_only, 0, scenario, state, None)
    except payload.PayloadError as exc:
        problem = str(exc)
    rows = checks.build(ctx.history, results, scenario, items, state.adjustments, state.acknowledgements, problem)
    return results, drivers_only, rows


def _payload(ctx, final, drivers_only, version_id: int, scenario: str, state: DraftState, totals: dict | None) -> dict:
    return payload.build(
        ctx.actuals,
        ctx.history,
        ctx.baseline,
        final,
        drivers_only,
        version_id=version_id,
        forecast_case=CASES.get(scenario, "Custom"),
        choices=state.methods,
        totals=totals,
    )


def _refuse_blocked(rows: list[checks.Check]) -> None:
    blocked = checks.blockers(rows)
    if not blocked:
        return
    first = blocked[0]
    what = "needs your comment" if first.status == "warning" else "must be fixed"
    more = f" ({len(blocked) - 1} more)" if len(blocked) > 1 else ""
    raise ApiError(422, "publish_checks", f"Not ready: this {what} first{more}. {first.text}")


def _publishes(conn, session_id: str) -> tuple[int, int]:
    """(left today, allowed per day), counted as the procedure counts them: UTC days."""
    cur = conn.cursor()
    row = cur.execute("SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = N'Publish.MaxPerSessionPerDay'").fetchone()
    allowed = int(row[0]) if row else 3
    used = cur.execute(
        "SELECT COUNT(*) FROM [plan].[ForecastVersion] WHERE SessionId = ? "
        "AND PublishedAtUtc >= CAST(CAST(SYSUTCDATETIME() AS DATE) AS DATETIME2(0))",
        session_id,
    ).fetchone()[0]
    return max(0, allowed - used), allowed


def _stamp(value) -> str | None:
    return value.isoformat() + "Z" if value else None


def _outcome(conn, row: drafts.Row, ctx: context.Context) -> PublishedOutcome:
    cur = conn.cursor()
    name, case, comment, by, at = cur.execute(
        "SELECT VersionName, ForecastCase, Comment, PublishedBy, PublishedAtUtc FROM [plan].[ForecastVersion] WHERE VersionId = ?",
        row.version_id,
    ).fetchone()
    key = 1000 + row.version_id
    revenue, = cur.execute(
        "SELECT SUM(f.Amount) FROM [rpt].[Financials] f JOIN [rpt].[Account] a ON a.AccountKey = f.AccountKey "
        "WHERE f.ScenarioKey = ? AND a.IsRevenue = 1",
        key,
    ).fetchone()
    ebitda, fcf, with_interest = cur.execute(
        "SELECT SUM(EBITDA), SUM(FreeCashFlow - InterestIncome), SUM(FreeCashFlow) FROM [rpt].[CashFlow] WHERE ScenarioKey = ?", key
    ).fetchone()
    cash = cur.execute("SELECT TOP (1) ClosingCash FROM [rpt].[CashFlow] WHERE ScenarioKey = ? ORDER BY DateKey DESC", key).fetchone()
    arr, = cur.execute(
        "SELECT SUM(ClosingARR) FROM [rpt].[RecurringRevenue] WHERE ScenarioKey = ? "
        "AND DateKey = (SELECT MAX(DateKey) FROM [rpt].[RecurringRevenue] WHERE ScenarioKey = ?)",
        key,
        key,
    ).fetchone()

    def number(v):
        return None if v is None else float(v)

    return PublishedOutcome(
        name=name,
        case=case,
        comment=comment,
        publishedBy=by,
        publishedAt=_stamp(at),
        visible=row.status == "Published",
        outdated=row.as_of != ctx.history.as_of,
        revenue=number(revenue),
        ebitda=number(ebitda),
        closingArr=number(arr),
        closingCash=number(cash[0] if cash else None),
        fcf=number(fcf),
        fcfWithInterest=number(with_interest),
    )


def view(conn, session_id: str, ctx: context.Context, scenario: str | None) -> PublishOut:
    """Everything the Publish page shows. Reads only."""
    row = drafts.current(conn, session_id)
    state = drafts.load(conn, session_id, ctx, row)
    known = {*CASES, *(c.id for c in state.custom)}
    chosen = scenario or state.ui.selected
    chosen = chosen if chosen in known else "base"
    results, _, rows = _evaluate(ctx, state, chosen)
    status = row.shown(ctx.history.as_of) if row else "Draft"
    stamps = (None, None, None)
    if row:
        stamps = (
            conn.cursor()
            .execute(
                "SELECT SubmittedAtUtc, ApprovedAtUtc, PublishedAtUtc FROM [plan].[ForecastVersion] WHERE VersionId = ?", row.version_id
            )
            .fetchone()
        )
    left, allowed = _publishes(conn, session_id)
    default_name = drafts.draft_name(ctx.history.months[0])
    suffix = suffix_of(row.version_id if row else None)
    return PublishOut(
        versionId=row.version_id if row else None,
        status=status,
        submittedAt=None if status == "Draft" else _stamp(stamps[0]),
        approvedAt=None if status == "Draft" else _stamp(stamps[1]),
        publishedAt=_stamp(stamps[2]),
        scenario=chosen,
        scenarioName=results[chosen].name,
        checks=[CheckOut(**vars(c), blocks=c.blocks) for c in rows],
        ready=not checks.blockers(rows),
        defaultName=default_name,
        nameSuffix=suffix,
        nameMax=NAME_LENGTH - len(suffix or " · v000000"),
        publishesLeft=left,
        publishesPerDay=allowed,
        published=_outcome(conn, row, ctx) if status == "Published" else None,
        reportUrl=settings.report_url(),
    )


def _own(conn, session_id: str, version_id: int) -> drafts.Row:
    row = drafts.current(conn, session_id, lock=True)
    if row is None or row.version_id != version_id:
        raise ApiError(404, "not_your_draft", "That is not your current version any more. Please reload the page.")
    return row


def submit(conn, session_id: str, ctx: context.Context, version_id: int, scenario: str) -> PublishOut:
    row = _own(conn, session_id, version_id)
    if row.shown(ctx.history.as_of) == "Draft":
        state = drafts.load(conn, session_id, ctx, row)
        _refuse_blocked(_evaluate(ctx, state, scenario)[2])
        if row.as_of != ctx.history.as_of:  # saved before a monthly roll: store it in today's months first
            drafts.save(conn, session_id, ctx, state)
        conn.cursor().execute(
            "UPDATE [plan].[ForecastVersion] SET [Status] = N'Submitted', SubmittedAtUtc = SYSUTCDATETIME(), ApprovedAtUtc = NULL, "
            "UpdatedAtUtc = SYSUTCDATETIME() WHERE VersionId = ?",
            version_id,
        )
    return view(conn, session_id, ctx, scenario)


def approve(conn, session_id: str, ctx: context.Context, version_id: int, scenario: str) -> PublishOut:
    row = _own(conn, session_id, version_id)
    status = row.shown(ctx.history.as_of)
    if status == "Draft":
        raise ApiError(409, "not_submitted", "Submit the forecast first (it changed, or it was not submitted yet).")
    if status == "Submitted":
        conn.cursor().execute(
            "UPDATE [plan].[ForecastVersion] SET [Status] = N'Approved', ApprovedAtUtc = SYSUTCDATETIME(), "
            "UpdatedAtUtc = SYSUTCDATETIME() WHERE VersionId = ?",
            version_id,
        )
    return view(conn, session_id, ctx, scenario)


def _texts(body: PublishRequest, version_id: int) -> tuple[str, str | None, str]:
    suffix = suffix_of(version_id)
    try:
        name = textfilter.clean(body.name, "name", NAME_LENGTH - len(suffix))
        comment = textfilter.clean(body.comment, "comment", COMMENT_LENGTH)
        nickname = textfilter.clean(body.nickname, "nickname", NICKNAME_LENGTH)
    except textfilter.TextError as exc:
        raise ApiError(422, "refused_text", str(exc)) from exc
    if not name:
        raise ApiError(422, "refused_text", "Give the version a name.")
    for what, text in (("name", name), ("nickname", nickname)):
        if _RESERVED.search(text):
            raise ApiError(422, "refused_text", f'The {what} cannot say "official" or "system": those mark the monthly forecast.')
    return name + suffix, comment or None, nickname or NO_NICKNAME


def _count(conn, key: str, limit: int, message: str) -> None:
    try:
        DbLimiter(conn).hit(key, 86_400, limit)
    except ApiError as exc:
        raise ApiError(429, "publish_limit", message, exc.headers) from exc


def publish(conn, session_id: str, ctx: context.Context, version_id: int, body: PublishRequest, network: str) -> PublishOut:
    """`network` is the salted hash of the visitor's address. Nothing is committed here."""
    row = _own(conn, session_id, version_id)
    if row.status in drafts.LOCKED:  # a repeated click, or an answer that got lost: it is published, say so
        return view(conn, session_id, ctx, body.scenario)
    if row.shown(ctx.history.as_of) != "Approved":
        raise ApiError(409, "not_approved", "Submit and approve the forecast first (it changed, or new actual months arrived).")
    state = drafts.load(conn, session_id, ctx, row)
    results, drivers_only, rows = _evaluate(ctx, state, body.scenario)
    _refuse_blocked(rows)
    name, comment, nickname = _texts(body, version_id)

    final = results[body.scenario]
    server = {
        "revenue": sum(final.revenue),
        "ebitda": sum(final.ebitda),
        "closingArr": final.operating.bridge["close"][-1],
        "closingCash": final.cash.close[-1],
    }
    shown = body.totals.model_dump()
    differs = [label for key, label in TOTALS if not abs(shown[key] - server[key]) <= checks.TOLERANCE_EUR]
    if differs:
        raise ApiError(
            409,
            "totals_differ",
            f"Nothing was published: the server's {', '.join(differs)} differ from your screen by more than €1. "
            "Reload the page, check the numbers and publish again.",
        )

    left, allowed = _publishes(conn, session_id)
    over = f"You have published {allowed} versions today, the most one visitor can. You can publish again after midnight UTC."
    if left <= 0:
        raise ApiError(429, "publish_limit", over)
    _count(
        conn,
        f"pub-net:{network}",
        settings.limit_publish_per_network_per_day(),
        "Your network has reached today's publish limit for this demo. Please try again after midnight UTC.",
    )
    _count(
        conn,
        "pub-all",
        settings.limit_publish_total_per_day(),
        "The demo has reached its publish limit for today. Please try again after midnight UTC.",
    )

    cur = conn.cursor()
    cur.execute("UPDATE [plan].[ForecastVersion] SET VersionName = ?, Comment = ? WHERE VersionId = ?", name, comment, version_id)
    document = _payload(ctx, final, drivers_only, version_id, body.scenario, state, shown)
    try:
        cur.execute(
            "EXEC [plan].[usp_PublishVersion] @VersionId = ?, @SessionId = ?, @PayloadJson = ?, @PublishedBy = ?",
            version_id,
            session_id,
            json.dumps(document),
            nickname,
        )
        cur.fetchall()  # the totals of the stored rows; the procedure has already compared them
        while cur.nextset():  # read to the end, or the connection stays busy (and a late error would go unseen)
            pass
    except pyodbc.Error as exc:
        number = re.search(r"\((50\d{3})\)", str(exc))
        log.error("publish of version %s refused by the database: %s", version_id, exc)
        if number and number.group(1) == "50004":
            raise ApiError(429, "publish_limit", over) from exc
        if number and number.group(1) == "50018":
            raise ApiError(
                409, "totals_differ", "Nothing was published: the stored totals would differ from your screen by more than €1."
            ) from exc
        raise ApiError(
            500, "publish_failed", f"Nothing was published: the database refused it (error {number.group(1) if number else 'unknown'})."
        ) from exc
    return view(conn, session_id, ctx, body.scenario)


def _run(action) -> PublishOut:
    try:
        with db.connection() as conn:
            return action(conn)
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc


@router.get("/publish", response_model=PublishOut)
def get_publish(scenario: str | None = None, session_id: str = Depends(sessions.require)) -> PublishOut:
    _limit_calculate(session_id)
    ctx = context.get()
    return _run(lambda conn: view(conn, session_id, ctx, scenario[:10] if scenario else None))


@router.post("/versions/{version_id}/submit", response_model=PublishOut)
def post_submit(version_id: int, body: WorkflowRequest, session_id: str = Depends(sessions.require)) -> PublishOut:
    _limit_calculate(session_id)
    ctx = context.get()
    return _run(lambda conn: submit(conn, session_id, ctx, version_id, body.scenario))


@router.post("/versions/{version_id}/approve", response_model=PublishOut)
def post_approve(version_id: int, body: WorkflowRequest, session_id: str = Depends(sessions.require)) -> PublishOut:
    _limit_calculate(session_id)
    ctx = context.get()
    return _run(lambda conn: approve(conn, session_id, ctx, version_id, body.scenario))


@router.post("/versions/{version_id}/publish", response_model=PublishOut)
def post_publish(version_id: int, body: PublishRequest, request: Request, session_id: str = Depends(sessions.require)) -> PublishOut:
    with db.connection() as conn:  # counted and committed on its own: refused attempts count too
        DbLimiter(conn).hit(f"publish:{session_id}", 60, settings.limit_publish_attempts_per_minute())
    network = sessions.ip_hash(sessions.client_ip(request))
    try:
        ctx = context.load()  # read afresh: what is published must match today's actual months
    except Exception as exc:
        raise DataUnavailable from exc
    return _run(lambda conn: publish(conn, session_id, ctx, version_id, body, network))
