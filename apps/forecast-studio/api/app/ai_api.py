"""The AI routes (milestone 4.8), needing a session. GET /ai/status says whether the AI can be used and how many runs this visitor
has left, for the counter in the top bar. It calls no AI and counts nothing. POST /ai/scenario turns a description into driver
changes (app/ai_scenario.py). POST /ai/commentary and /ai/bridge-summary have Claude write the text under the P&L and the EBITDA
bridge from facts computed by code (app/commentary.py); a text that does not pass the checker is replaced by the code's own.
None of them saves anything."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from engine import calculate

from . import ai_budget, ai_client, ai_scenario, commentary, context, db, scenarios_api, sessions, settings, textfilter
from .ai_models import FEATURES, model_for
from .calc_api import _limit_calculate
from .errors import ApiError, DataUnavailable
from .pl_api import compute_pl
from .schemas import (
    AiAnswerOut,
    AiChangeOut,
    AiEffectOut,
    AiIgnoredOut,
    AiQuestionOut,
    AiScenarioOut,
    AiScenarioRequest,
    AiTextOut,
    PlRequest,
    ScenariosRequest,
)

log = logging.getLogger("forecast-api")
router = APIRouter()

MAX_OWN_SCENARIOS = 5
EFFECT = (
    ("revenue", "Revenue, next 12 months", "revenue"),
    ("ebitda", "EBITDA, next 12 months", "ebitda"),
    ("arrEnd", "ARR at the end", "arr_end"),
    ("lowestCash", "Lowest cash point", "lowest_cash"),
    ("cashEnd", "Cash at the end", "cash_end"),
)


class AiStatus(BaseModel):
    available: bool
    reason: str | None  # off, session_limit, network_limit or resting
    message: str | None  # one plain sentence for the page
    runsLeft: int
    runsPerHour: int


def cheapest_call_usd() -> float | None:
    """The smallest worst cost of a call, or None when no feature can be used (no key, or no priced model)."""
    if not settings.anthropic_api_key():
        return None
    costs = [model.worst_cost(feature) for name, feature in FEATURES.items() if (model := model_for(name))]
    return min(costs) if costs else None


@router.get("/ai/status", response_model=AiStatus)
def status(request: Request, session_id: str = Depends(sessions.require)) -> AiStatus:
    cheapest = cheapest_call_usd()
    if cheapest is None:
        allowance = ai_budget.Allowance(0, "off")
    else:
        try:
            with db.connection() as conn:
                allowance = ai_budget.allowance(conn, session_id, sessions.ip_hash(sessions.client_ip(request)), cheapest)
        except Exception as exc:
            raise DataUnavailable from exc
    return AiStatus(
        available=allowance.reason is None,
        reason=allowance.reason,
        message=ai_client.MESSAGES[allowance.reason] if allowance.reason else None,
        runsLeft=allowance.runs_left,
        runsPerHour=settings.limit_ai_per_session_per_hour(),
    )


@router.post("/ai/scenario", response_model=AiScenarioOut)
def post_scenario(body: AiScenarioRequest, request: Request, session_id: str = Depends(sessions.require)) -> AiScenarioOut:
    """Everything that can be refused is refused before a run is used."""
    _limit_calculate(session_id)
    try:
        text = textfilter.clean(body.text, "description", 500)  # the same filter as publishing
    except textfilter.TextError as exc:
        raise ApiError(422, "invalid_input", str(exc)) from exc
    if not text:
        raise ApiError(422, "invalid_input", "Describe the scenario first.")
    try:
        answer = textfilter.clean(body.clarification, "answer", ai_scenario.MAX_CLARIFICATION)  # the visitor's own words too
    except textfilter.TextError as exc:
        raise ApiError(422, "invalid_input", str(exc)) from exc
    taken = {c.id for c in body.custom}
    number = next((n for n in range(1, MAX_OWN_SCENARIOS + 1) if f"ai{n}" not in taken), None)
    if number is None or len(body.custom) >= MAX_OWN_SCENARIOS:
        raise ApiError(422, "invalid_input", f"You have {MAX_OWN_SCENARIOS} scenarios of your own. Remove one to make room.")
    ctx = context.get()
    base = body.drivers or ctx.defaults
    try:
        before = calculate(ctx.history, base, body.adjustments, ctx.settings, "base").kpis
        user = ai_scenario.user_message(ctx.history, base, text, answer)
    except (ValueError, IndexError, KeyError) as exc:
        raise ApiError(422, "invalid_input", "The drivers do not fit the data.") from exc

    out = AiScenarioOut(status="ok", message=None, id=f"ai{number}", name=f"AI scenario {number}")
    try:
        proposal = ai_client.ask(
            "scenario",
            session_id=session_id,
            network=sessions.ip_hash(sessions.client_ip(request)),
            system=ai_scenario.SYSTEM,
            user=user,
            answer=ai_scenario.Proposal,
        )
    except ai_client.Unavailable as exc:
        return out.model_copy(update={"status": exc.reason, "message": exc.message})

    question = ai_scenario.asked(proposal, text, answer)
    if question:  # ask first, propose nothing: the answer is a second request (and a second run)
        out.question = AiQuestionOut(text=question.text, answers=[AiAnswerOut(label=a, says=s) for a, s in question.answers])
        log.info(json.dumps({"event": "ai_scenario", "asked": True, "answers": len(question.answers)}))
        return out

    applied = ai_scenario.apply(ctx.history, base, proposal, f"{text} {answer}", out.name)
    out.changes = [AiChangeOut(**vars(line)) for line in applied.changes]
    out.ignored = [AiIgnoredOut(what=what, why=why) for what, why in applied.ignored]
    out.notes = applied.notes
    if applied.changes:
        after = calculate(ctx.history, applied.drivers, body.adjustments, ctx.settings, out.id, out.name).kpis
        out.effect = [AiEffectOut(id=i, label=label, base=getattr(before, k), proposed=getattr(after, k)) for i, label, k in EFFECT]
        out.drivers = applied.drivers
    counts = {"applied": len(out.changes), "ignored": len(out.ignored), "answered": bool(answer)}
    log.info(json.dumps({"event": "ai_scenario", **counts}))  # counts only
    return out


def _write(feature: str, writing: commentary.Writing, request: Request, session_id: str, system: str, answer, check, lines) -> AiTextOut:
    """Claude's text if it passes the checker (asked twice at most), otherwise the code's own with the reason."""
    try:
        written = ai_client.ask(
            feature,
            session_id=session_id,
            network=sessions.ip_hash(sessions.client_ip(request)),
            system=system,
            user=commentary.user_message(writing),
            answer=answer,
            check=lambda a: check(a, writing),
        )
    except ai_client.Unavailable as exc:
        return AiTextOut(status=exc.reason, message=exc.message, lines=writing.lines)
    return AiTextOut(status="ok", message=None, lines=lines(written))


@router.post("/ai/commentary", response_model=AiTextOut)
def post_commentary(body: PlRequest, request: Request, session_id: str = Depends(sessions.require)) -> AiTextOut:
    _limit_calculate(session_id)
    ctx = context.get()
    table = compute_pl(
        ctx,
        selected=body.selected,
        drivers=body.drivers,
        overrides=body.overrides,
        custom=body.custom,
        adjustments=body.adjustments,
        view=body.view,
        compare=body.compare,
        methods=body.methods,
    ).table
    writing = commentary.pl_writing(table, ctx.history.dims, body.compare)
    if writing is None:  # refused before a run is used
        raise ApiError(422, "invalid_input", "Choose something to compare with that differs from this scenario.")
    return _write(
        "commentary",
        writing,
        request,
        session_id,
        commentary.SYSTEM_COMMENTARY,
        commentary.Commentary,
        commentary.check_commentary,
        lambda a: [b.text for b in a.bullets],
    )


@router.post("/ai/bridge-summary", response_model=AiTextOut)
def post_bridge_summary(body: ScenariosRequest, request: Request, session_id: str = Depends(sessions.require)) -> AiTextOut:
    _limit_calculate(session_id)
    ctx = context.get()
    writing = commentary.bridge_writing(scenarios_api.build(ctx, body).bridge, ctx.history.months)
    if writing is None:
        raise ApiError(422, "invalid_input", "Pick two versions that differ.")
    return _write(
        "bridge",
        writing,
        request,
        session_id,
        commentary.SYSTEM_BRIDGE,
        commentary.Summary,
        commentary.check_summary,
        lambda a: [a.sentence],
    )
