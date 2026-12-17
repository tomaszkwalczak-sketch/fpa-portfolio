"""GET /context: the fixed data the pages show next to the forecast (FORECAST_STUDIO.md section 3), needing a session.

`/bootstrap` stays the small open route of milestone 4.0 (as-of month and one revenue number; it wakes the app and is used by the
smoke test). Everything with a lot of numbers sits behind the session.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends

from engine import ENGINE_VERSION

from . import context, db, sessions, settings, view_api
from .defaults import cost_history
from .drafts import DRAFT_LABEL, draft_name
from .history import Actuals
from .schemas import (
    AccountOut,
    ActualOut,
    BudgetOut,
    ContextOut,
    CostRefOut,
    DepartmentOut,
    DimsOut,
    FyLeadOut,
    MetricSeries,
    OpenDealOut,
    PublishedKpis,
    PublishedOut,
)
from .series import VersionSeries, ViewSeries

router = APIRouter()


def _sum_or_none(values: list[float | None]) -> float | None:
    return None if any(v is None for v in values) else sum(v for v in values if v is not None)


def metric_series(
    accounts: dict[str, str],
    pl: dict[str, list[float | None]],
    arr: list[float | None],
    cash: list[float | None],
    size: int,
) -> MetricSeries:
    """Revenue, EBITDA, ARR and cash from a P&L by account. A month with a missing account is None (never a partial sum)."""
    revenue: list[float | None] = []
    ebitda: list[float | None] = []
    for m in range(size):
        rev_parts = [pl[c][m] for c, kind in accounts.items() if kind == "rev"]
        cost_parts = [pl[c][m] for c, kind in accounts.items() if kind != "rev"]
        rev, cost = _sum_or_none(rev_parts), _sum_or_none(cost_parts)
        revenue.append(rev)
        ebitda.append(None if rev is None or cost is None else rev - cost)
    return MetricSeries(revenue=revenue, ebitda=ebitda, arr=arr, cash=cash)


def _published(a: Actuals, v: VersionSeries) -> PublishedOut:
    kinds = {x.code: x.kind for x in a.dims.accounts}
    series = metric_series(kinds, v.pl, v.arr_close, v.cash_close, 12)
    kpis = None
    if (
        v.aligned
        and None not in series.revenue
        and None not in series.ebitda
        and v.arr_close[-1] is not None
        and v.cash_close[-1] is not None
    ):
        kpis = PublishedKpis(
            revenue=sum(series.revenue),  # type: ignore[arg-type]
            ebitda=sum(series.ebitda),  # type: ignore[arg-type]
            arrEnd=v.arr_close[-1],
            cashEnd=v.cash_close[-1],
        )
    return PublishedOut(
        name=v.name,
        asOf=v.as_of.isoformat(),
        publishedAt=v.published_at,
        aligned=v.aligned,
        pl=v.pl,
        headcount=v.headcount,
        series=series,
        kpis=kpis,
    )


def _budget_rate(a: Actuals) -> float | None:
    """`Fx.BudgetRateUsd` (migration V018). Optional: the API may be deployed before the migration, and then shows no line."""
    try:
        rate = float(a.settings["Fx.BudgetRateUsd"])
    except (KeyError, ValueError):
        return None
    return rate if rate > 0 else None


def build_context(a: Actuals, s: ViewSeries) -> ContextOut:
    kinds = {x.code: x.kind for x in a.dims.accounts}
    actual_pl = {c: list(v) for c, v in a.pl.items()}
    actual_series = metric_series(kinds, actual_pl, list(s.arr_close), list(s.cash_close), 12)  # type: ignore[arg-type]
    budget_series = metric_series(kinds, s.budget_pl, s.budget_arr, s.budget_cash, 24)
    lead = None
    if s.lead is not None:
        lead = FyLeadOut(
            months=[d.isoformat() for d in s.lead.months],
            pl=s.lead.pl,
            headcount=s.lead.headcount,
            series=metric_series(kinds, dict(s.lead.pl), list(s.lead.arr_close), list(s.lead.cash_close), len(s.lead.months)),  # type: ignore[arg-type]
        )
    return ContextOut(
        engineVersion=ENGINE_VERSION,
        asOf=a.as_of.isoformat(),
        months=[d.isoformat() for d in a.forecast_months],
        histMonths=[d.isoformat() for d in a.hist_months],
        draftName=draft_name(a.forecast_months[0]),
        draftLabel=DRAFT_LABEL,
        dims=DimsOut(
            regions=list(a.dims.regions),
            products=list(a.dims.products),
            accounts=[AccountOut(code=x.code, name=x.name, kind=x.kind, function=x.function) for x in a.dims.accounts],
            departments=[
                DepartmentOut(name=d.name, headcountNow=hc, payrollAccount=d.payroll_account)
                for d, hc in zip(a.dims.departments, a.hc_close, strict=True)
            ],
        ),
        actual=ActualOut(pl=actual_pl, subscriptionByProduct=s.sub_by_product, headcount=s.headcount, series=actual_series),
        fyLead=lead,
        budget=BudgetOut(name=s.budget_name, pl=s.budget_pl, headcount=s.budget_headcount, series=budget_series),
        lastPublished=_published(a, s.last_published) if s.last_published else None,
        refreshTimes=settings.refresh_times(),
        openDeals=[
            OpenDealOut(name=o.name, region=o.region, product=o.product, stage=o.stage, arr=o.arr, probPct=o.prob * 100, month=o.month)
            for o in a.open_deals
        ],
        costHistory={
            code: {method: CostRefOut(val=val, seas=seas) for method, (val, seas) in by_method.items()}  # type: ignore[misc]
            for code, by_method in cost_history(a).items()
        },
        fxActualRate=a.fx_ref,
        fxBudgetRate=_budget_rate(a),
    )


@router.get("/context", response_model=ContextOut)
def get_context(_session: str = Depends(sessions.require)) -> ContextOut:
    ctx = context.get()
    out = build_context(ctx.actuals, ctx.series)
    if out.lastPublished is None:
        return out
    try:
        with db.connection() as conn:
            viewable = view_api.official_viewable(conn, ctx)
    except Exception:  # unknown: leave the row clickable, the view itself says what is wrong
        viewable = True
    if viewable:
        return out
    first = out.months[0]  # the first forecast month: the next official forecast starts one month later
    year, month = int(first[:4]), int(first[5:7])
    nxt = date(year + month // 12, month % 12 + 1, 1)
    shown = out.lastPublished.model_copy(update={"viewable": False, "viewableFrom": draft_name(nxt)})
    return out.model_copy(update={"lastPublished": shown})
