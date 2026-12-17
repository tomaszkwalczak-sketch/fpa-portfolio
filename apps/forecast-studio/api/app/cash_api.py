"""POST /cash: what the Cash page shows for a draft's selected scenario. It saves nothing."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from engine.calculate import PRESETS

from . import cash, context, scenarios, sessions
from .attention import month_label
from .calc_api import _limit_calculate, _results
from .errors import ApiError
from .schemas import CalculateRequest, CashOut

router = APIRouter()


def build(ctx: context.Context, body: CalculateRequest) -> CashOut:
    results = _results(ctx, body, body.adjustments)
    if body.selected not in results:
        raise ApiError(422, "invalid_input", f"There is no scenario called {body.selected}.")
    order = [*PRESETS, *[c.id for c in body.custom]]
    chosen = results[body.selected]
    history, cov = ctx.history, ctx.settings.covenants
    return CashOut(
        asOf=history.as_of.isoformat(),
        months=[m.isoformat() for m in history.months],
        scenario=chosen.id,
        scenarioName=chosen.name,
        adjustmentCount=sum(a.on for a in body.adjustments),
        minLiquidity=cov.min_liquidity,
        facility=cov.revolver,
        kpis=cash.kpis(chosen, history, cov, scenarios.published_source(ctx.series)),
        tags=cash.tags(ctx.actuals.settings, ctx.settings),
        rows=cash.rows(chosen),
        waterfall=cash.waterfall(chosen),
        quarters=[month_label(t.test_date) for t in chosen.covenants],
        covenants=cash.covenant_views(results, order, history.months),
    )


@router.post("/cash", response_model=CashOut)
def post_cash(body: CalculateRequest, session_id: str = Depends(sessions.require)) -> CashOut:
    _limit_calculate(session_id)
    return build(context.get(), body)
