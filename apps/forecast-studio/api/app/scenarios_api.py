"""POST /scenarios: what the Scenarios page shows for a draft. It saves nothing."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from engine.calculate import PRESETS

from . import context, scenarios, sessions
from .calc_api import _limit_calculate, _results
from .errors import ApiError
from .schemas import OptionOut, ScenariosOut, ScenariosRequest

router = APIRouter()


def build(ctx: context.Context, body: ScenariosRequest) -> ScenariosOut:
    results = _results(ctx, body, body.adjustments)
    order = [*PRESETS, *[c.id for c in body.custom]]
    history = ctx.history
    sources = [scenarios.scenario_source(results[sid]) for sid in order]
    sources.append(scenarios.budget_source(ctx.series, history.months))
    published = scenarios.published_source(ctx.series)
    if published:
        sources.append(published)
    by_id = {s.id: s for s in sources}
    for side in (body.fromId, body.toId):
        if side not in by_id:
            raise ApiError(422, "invalid_input", f"There is nothing called {side} to compare.")
    return ScenariosOut(
        asOf=history.as_of.isoformat(),
        months=[m.isoformat() for m in history.months],
        adjustmentCount=sum(a.on for a in body.adjustments),
        cards=scenarios.cards(
            results,
            order,
            body.drivers,
            ctx.defaults,
            dict(body.overrides),
            history.months[11],
            {c.id: c.drivers for c in body.custom},
            history.dims,
        ),
        views=scenarios.compare_views(sources, history, ctx.settings.covenants, leads=scenarios.build_leads(sources, ctx)),
        options=[OptionOut(id=s.id, name=f"{s.name} · last official" if s.kind == "published" else s.name) for s in sources],
        bridge=scenarios.bridge(by_id[body.fromId], by_id[body.toId], history.dims, history.months),
    )


@router.post("/scenarios", response_model=ScenariosOut)
def post_scenarios(body: ScenariosRequest, session_id: str = Depends(sessions.require)) -> ScenariosOut:
    _limit_calculate(session_id)
    return build(context.get(), body)
