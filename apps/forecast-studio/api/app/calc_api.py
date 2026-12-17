"""POST /calculate, POST /adjustments/preview and GET /drivers/default."""

from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Depends, Request

from engine import ENGINE_VERSION, calculate, calculate_all
from engine.calculate import PRESETS, ScenarioResult, apply_preset
from engine.drivers import Drivers
from engine.kpis import worst_case

from . import adjustments, attention, baseline, context, db, sessions, settings
from .errors import ApiError
from .pl_api import drivers_of
from .ratelimit import DbLimiter
from .schemas import (
    AdjustmentEffect,
    AttentionOut,
    CalculateRequest,
    CalculateResponse,
    CovenantOut,
    DeptOut,
    DetailOut,
    KpisOut,
    NegativeOut,
    PreviewOut,
    PreviewRequest,
    ScenarioOut,
    SeriesOut,
    WorstCaseOut,
)

log = logging.getLogger("forecast-api")
router = APIRouter()


def _limit_calculate(session_id: str) -> None:
    with db.connection() as conn:
        DbLimiter(conn).hit(f"calc:{session_id}", 60, settings.limit_calculate_per_minute())


def _covenant(c) -> CovenantOut:
    return CovenantOut(
        testDate=c.test_date.isoformat(), month=c.month, ltmEbitda=c.ltm_ebitda, minLtmEbitda=c.min_ltm_ebitda, ltmOk=c.ltm_ok,
        minCash=c.min_cash, minLiquidity=c.min_liquidity, liquidityOk=c.liquidity_ok, netLeverage=c.net_leverage,
        maxNetLeverage=c.max_net_leverage, leverageOk=c.leverage_ok, ok=c.ok,
    )  # fmt: skip


def _kpis(k) -> KpisOut:
    return KpisOut(
        revenue=k.revenue,
        ebitda=k.ebitda,
        ebitdaMargin=k.ebitda_margin,
        arrEnd=k.arr_end,
        lowestCash=k.lowest_cash,
        lowestCashMonth=k.lowest_cash_month,
        cashEnd=k.cash_end,
        fcf=k.fcf,
        fcfPctOfEbitda=k.fcf_pct_of_ebitda,
        grossMargin=k.gross_margin,
        headcountEnd=k.headcount_end,
    )  # fmt: skip


def preset_text(scenario_id: str) -> str | None:
    """How Upside and Downside are made from Base, in words with the engine's own multipliers."""
    if scenario_id not in PRESETS or scenario_id == "base":
        return None
    p = PRESETS[scenario_id]
    parts = [f"new business × {p['nb']:.2f}", f"churn × {p['churn']:.2f}", f"expansion × {p['exp']:.2f}"]
    if p["fx_end"] is not None:
        parts.append(f"EUR/USD {p['fx_end']:.2f} in the last month")
    return f"{p['name']} is Base with {', '.join(parts)}."


def _reference(ctx: context.Context, body: CalculateRequest) -> KpisOut:
    """The selected scenario as it would be with the default drivers and the same adjustments."""
    drivers = apply_preset(ctx.defaults, body.selected) if body.selected in PRESETS else ctx.defaults
    return _kpis(calculate(ctx.history, drivers, body.adjustments, ctx.settings, body.selected).kpis)


def _constant_currency(ctx: context.Context, body: CalculateRequest, drivers: Drivers, selected: ScenarioResult) -> dict:
    """The P&L with the rate held at the last actual one; the same drivers and adjustments otherwise."""
    ref = ctx.history.fx_ref
    if drivers.fx.start == ref and drivers.fx.end == ref:
        return selected.pl
    flat = drivers.model_copy(update={"fx": drivers.fx.model_copy(update={"start": ref, "end": ref})})
    return calculate(ctx.history, flat, body.adjustments, ctx.settings, body.selected).pl


def _scenario(r: ScenarioResult) -> ScenarioOut:
    return ScenarioOut(
        id=r.id,
        name=r.name,
        kpis=_kpis(r.kpis),
        series=SeriesOut(revenue=r.revenue, ebitda=r.ebitda, arr=r.operating.bridge["close"], cash=r.cash.close),
        covenants=[_covenant(c) for c in r.covenants],
        flags=r.flags,
    )


def _worst_case(results: dict[str, ScenarioResult]) -> list[WorstCaseOut]:
    out: list[WorstCaseOut] = []
    for q in worst_case({sid: r.covenants for sid, r in results.items()}):
        sid, test = q.ltm
        floor = test.min_ltm_ebitda  # the same for every scenario on one date
        out.append(
            WorstCaseOut(
                testDate=q.test_date.isoformat(),
                lowestLtmHeadroom=None if floor is None else test.ltm_ebitda - floor,
                lowestLtmScenario="" if floor is None else sid,
                lowestCash=q.liquidity[1].min_cash,
                lowestCashScenario=q.liquidity[0],
            )
        )
    return out


def _detail(ctx: context.Context, r: ScenarioResult) -> DetailOut:
    op, cash = r.operating, r.cash
    dims = ctx.history.dims
    cells: dict[str, list[AdjustmentEffect]] = {
        f"{code}|{m}": [AdjustmentEffect(id=i, amount=d) for i, d in entries] for (code, m), entries in r.adjustment_cells.items()
    }
    return DetailOut(
        pl=r.pl,
        plBeforeAdjustments=op.pl,
        arrBridge=op.bridge,
        arrBridgeByRegion=op.bridge_by_region,
        subscriptionByProduct=op.sub_by_product,
        departments=[
            DeptOut(name=d.name, close=x.close, hires=x.hires, leavers=x.leave, costPerHead=x.cph, payroll=x.pay)
            for d, x in zip(dims.departments, op.dept, strict=True)
        ],
        headcountTotal=op.hc_total,
        cash={
            "opening": cash.open,
            "receiptsSubscription": cash.rc_s,
            "receiptsUsage": cash.rc_u,
            "receiptsServices": cash.rc_p,
            "receipts": cash.rc,
            "payroll": cash.pay,
            "suppliers": cash.sup_t,
            "tax": cash.tax,
            "capex": cash.capex,
            "interest": cash.interest,
            "netCashFlow": cash.net,
            "closing": cash.close,
            "freeCashFlow": cash.fcf,
        },  # fmt: skip
        cashSuppliersByFunction=cash.sup,
        capex=op.capex,
        fx=op.fx,
        adjustmentCells=cells,
    )


def _attention(ctx: context.Context, results: dict[str, ScenarioResult], body: CalculateRequest, base: Drivers) -> list[AttentionOut]:
    items = attention.build_items(
        attention.AttentionInput(
            results=results,
            selected=body.selected,
            drivers=base,
            defaults=ctx.defaults,
            dims=ctx.history.dims,
            overrides=dict(body.overrides),
            adjustments=body.adjustments,
            months=list(ctx.history.months),
            actuals_check=ctx.series.actuals_check,
            model=baseline.summary(ctx.baseline, ctx.revenue_accounts, body.methods),  # None until the job has run
            accounts={a.code: a.name for a in ctx.history.dims.accounts},
        )
    )
    return [AttentionOut(id=i.id, severity=i.severity, text=i.text, target=i.target) for i in items]  # type: ignore[arg-type]


def _results(ctx: context.Context, body: CalculateRequest, adjusted: list) -> dict[str, ScenarioResult]:
    """Every scenario of the draft, with the given adjustments."""
    try:
        return calculate_all(
            ctx.history,
            body.drivers or ctx.defaults,
            adjusted,
            ctx.settings,
            dict(body.overrides),
            [(c.id, c.name, c.drivers) for c in body.custom],
        )
    except ValueError as exc:  # the drivers do not fit the database's regions, products or departments
        raise ApiError(422, "invalid_input", f"The drivers do not fit the data: {exc}") from exc


def preview_adjustment(ctx: context.Context, body: PreviewRequest) -> PreviewOut:
    """The account before and after one adjustment, what it does to EBITDA and whether it may be saved."""
    candidate = body.candidate.model_copy(update={"on": True})  # the preview of a switched-off one shows what it would do
    others = [a for a in body.adjustments if a.id != body.replacing]
    before = _results(ctx, body, others)
    after = _results(ctx, body, [*others, candidate])
    if body.selected not in after:
        raise ApiError(422, "invalid_input", f"There is no scenario called {body.selected}.")
    account = next((a for a in ctx.history.dims.accounts if a.code == candidate.acc), None)
    if account is None or candidate.acc not in after[body.selected].pl:
        raise ApiError(422, "invalid_input", f"There is no account {candidate.acc} in the P&L.")
    months = ctx.history.months
    clash = adjustments.replace_clash([*[a for a in others if a.acc == candidate.acc], candidate])
    problem = (
        adjustments.clash_message(account.name, months[clash[1]])
        if clash
        else adjustments.below_zero_message(before, after, account.code, account.name, months)
    )
    return PreviewOut(
        account=account.code,
        before=before[body.selected].pl[account.code],
        after=after[body.selected].pl[account.code],
        ebitdaEffect=sum(after[body.selected].ebitda) - sum(before[body.selected].ebitda),
        problem=problem,
        warnings=adjustments.warnings(candidate, others, months),
    )


@router.post("/adjustments/preview", response_model=PreviewOut)
def post_preview(body: PreviewRequest, session_id: str = Depends(sessions.require)) -> PreviewOut:
    _limit_calculate(session_id)
    return preview_adjustment(context.get(), body)


@router.post("/calculate", response_model=CalculateResponse)
def post_calculate(body: CalculateRequest, request: Request, session_id: str = Depends(sessions.require)) -> CalculateResponse:
    _limit_calculate(session_id)
    started = time.perf_counter()
    ctx = context.get()
    base = body.drivers or ctx.defaults
    results = _results(ctx, body, body.adjustments)
    if body.selected not in results:
        raise ApiError(422, "invalid_input", f"There is no scenario called {body.selected}.")
    request.state.calc_ms = round((time.perf_counter() - started) * 1000, 1)
    order = [*PRESETS, *[c.id for c in body.custom]]
    selected_drivers = drivers_of(body.selected, base, body.overrides, body.custom)
    return CalculateResponse(
        engineVersion=ENGINE_VERSION,
        asOf=ctx.history.as_of.isoformat(),
        months=[m.isoformat() for m in ctx.history.months],
        selected=body.selected,
        scenarios=[_scenario(results[s]) for s in order],
        worstCase=_worst_case(results),
        detail=_detail(ctx, results[body.selected]),
        attention=_attention(ctx, results, body, base),
        drivers=selected_drivers,
        reference=_reference(ctx, body),
        presetText=preset_text(body.selected),
        negatives=[
            NegativeOut(scenario=n.scenario, scenarioName=results[n.scenario].name, account=n.account, month=n.month)
            for n in adjustments.negatives(results, body.adjustments)
        ],
        plConstantCurrency=_constant_currency(ctx, body, selected_drivers, results[body.selected]),
    )


@router.get("/drivers/default", response_model=Drivers)
def get_default_drivers(session_id: str = Depends(sessions.require)) -> Drivers:
    """The default drivers derived from the last 12 actual months (a new draft starts from these)."""
    return context.get().defaults
