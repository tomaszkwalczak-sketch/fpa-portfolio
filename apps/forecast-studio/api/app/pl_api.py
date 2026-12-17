"""POST /pl: the P&L table of the selected scenario for the screen (FORECAST_STUDIO.md section 5.7)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from fastapi import APIRouter, Depends, Request

from engine import calculate_all
from engine.calculate import ScenarioResult, apply_preset
from engine.drivers import Adjustment, Drivers

from . import attention, baseline, commentary, context, db, series, sessions, settings
from .errors import ApiError
from .plview import CompareSource, PlTable, build_pl, fiscal_year_of, fy_name
from .ratelimit import DbLimiter
from .schemas import AdjustmentEffect, CommentaryOut, PlCellOut, PlOut, PlRequest, PlRowOut, StatRangeOut

router = APIRouter()
NO_COMPARE = "none"


@dataclass
class PlResult:
    table: PlTable
    anomaly_months: list[int]
    scenario_name: str
    statistical: dict[str, baseline.StatRange]  # "<account>|<month>" and "rev|<month>" -> the statistical forecast and its 80% range
    forecast_accounts: set[str]  # the accounts the baseline forecasts (it has series for them)
    result: ScenarioResult  # the scenario the table was made from (the export's cash sheet uses it)


def compute_pl(
    ctx: context.Context,
    *,
    selected: str,
    drivers: Drivers | None,
    overrides: dict,
    custom: list,
    adjustments: list[Adjustment],
    view: str,
    compare: str,
    methods: dict[str, str] | None = None,
    stored: tuple[series.VersionSeries, str | None] | None = None,
    stored_name: str | None = None,
) -> PlResult:
    """`stored`: a published version being looked at (its stored figures, and the scenario it was published as). When the scenario on
    screen is that scenario, the table shows the stored figures, as published, instead of recalculating the version's inputs."""
    base = drivers or ctx.defaults
    try:
        results = calculate_all(ctx.history, base, adjustments, ctx.settings, dict(overrides), [(c.id, c.name, c.drivers) for c in custom])
    except ValueError as exc:
        raise ApiError(422, "invalid_input", f"The drivers do not fit the data: {exc}") from exc
    if selected not in results:
        raise ApiError(422, "invalid_input", f"There is no scenario called {selected}.")
    source: CompareSource | None = None
    fiscal_year = False
    notice: str | None = None
    if compare == "budget":
        # the Budget is a fiscal year, so the table is that fiscal year: its actual months, then its forecast months (never 12 forecast
        # months beside the Budget's 10; the forecast months of the next fiscal year are not in this view)
        budget = ctx.series.budget_pl
        fy = fiscal_year_of(ctx.history.months[0])
        positions = [i for i, d in enumerate(ctx.actuals.hist_months) if fiscal_year_of(d) == fy]
        positions += [12 + m for m, d in enumerate(ctx.history.months) if fiscal_year_of(d) == fy]
        name = f"{ctx.series.budget_name} {fy_name(ctx.history.months[0])}"
        if all(budget.get(a.code, [None] * 24)[i] is not None for a in ctx.history.dims.accounts for i in positions):
            forecast_side = {code: values[12:] for code, values in budget.items()}
            actual_side = {code: values[:12] for code, values in budget.items()}
            source = CompareSource(name, forecast_side, actual_side)
            fiscal_year = True
        else:
            notice = f"There is no {name} yet, so the next 12 months are shown without a comparison."
    elif compare == "published":
        if ctx.series.last_published is None:
            raise ApiError(422, "invalid_input", "No version has been published yet.")
        source = CompareSource(ctx.series.last_published.name, ctx.series.last_published.pl)
    elif compare != NO_COMPARE:
        if compare not in results or compare == selected:
            raise ApiError(422, "invalid_input", f"There is nothing called {compare} to compare with.")
        other = results[compare]
        source = CompareSource(other.name, {code: list(values) for code, values in other.pl.items()})
    chosen = results[selected]
    from_stored = stored is not None and stored[1] == chosen.name
    if from_stored:
        dims = ctx.history.dims
        pl = {code: [float(v) for v in values] for code, values in stored[0].pl.items()}  # type: ignore[index, union-attr]
        revenue = [sum(pl[c][m] for c in dims.revenue_accounts) for m in range(12)]
        costs = [sum(pl[a.code][m] for a in dims.accounts if a.kind != "rev") for m in range(12)]
        chosen = replace(chosen, pl=pl, adjustment_cells={}, revenue=revenue, ebitda=[r - c for r, c in zip(revenue, costs, strict=True)])
    table = build_pl(
        dims=ctx.history.dims,
        result=chosen,
        drivers=drivers_of(selected, base, overrides, custom),
        actual_pl=ctx.actuals.pl,
        actual_sub_by_product=ctx.series.sub_by_product,
        actual_months=list(ctx.actuals.hist_months),
        forecast_months=list(ctx.history.months),
        view=view,
        compare=source,
        fiscal_year=fiscal_year,
    )
    table.notice = notice
    if from_stored:
        table.stored_name = stored_name
        table.adjustment_cells = {}
        for cell in table.cells.values():
            cell.made_of = (
                f"The stored figure of {stored_name}, as published. A published version keeps its figures, not each driver's share in them."
            )
    if notice:
        table.period_line = f"{table.period_line} · {notice}"
    model = baseline.summary(ctx.baseline, ctx.revenue_accounts, methods)
    forecast_accounts = {a.code for a in ctx.history.dims.accounts if a.kind in ("rev", "np")}
    shown = len(table.forecast_months)
    anomalies = [m for m in attention.anomalies(chosen.revenue, model) if m < shown]  # only the months the table has
    return PlResult(table, anomalies, chosen.name, _statistical_cells(ctx, methods), forecast_accounts, chosen)


def _statistical_cells(ctx: context.Context, methods: dict[str, str] | None = None) -> dict[str, baseline.StatRange]:
    """For every account that has baseline series (revenue and the 8 non-payroll accounts) and for total revenue: the statistical forecast
    and range of each forecast month, for the History tab of the cell detail."""
    data = ctx.baseline
    if data is None:
        return {}
    out: dict[str, baseline.StatRange] = {}
    for account in {s.account for s in data.series.values()}:
        for m in range(12):
            r = baseline.account_range(data, account, m, methods)
            if r:
                out[f"{account}|{m}"] = r
    forecast, lo, hi = baseline.revenue_total(data, ctx.revenue_accounts, methods)
    label = "your chosen method of each series" if methods else "the most accurate method of each series"
    for m in range(12):
        out[f"rev|{m}"] = baseline.StatRange(label, forecast[m], lo[m], hi[m])
    return out


def drivers_of(selected: str, base: Drivers, overrides: dict, custom: list) -> Drivers:
    """The drivers a scenario is calculated with: Base's own, the draft's drivers for that scenario, or the preset of Base."""
    if selected == "base":
        return base
    if selected in overrides:
        return overrides[selected]
    for c in custom:
        if c.id == selected:
            return c.drivers
    return apply_preset(base, selected)


def _stat_out(s: baseline.StatRange | None) -> StatRangeOut | None:
    return None if s is None else StatRangeOut(method=s.method, forecast=s.forecast, lo=s.lo, hi=s.hi)


def to_out(r: PlResult) -> PlOut:
    t = r.table
    return PlOut(
        scenario=t.scenario_id,
        scenarioName=t.scenario_name,
        compareName=t.compare_name,
        compareMonths=t.compare_months,
        mode=t.mode,  # type: ignore[arg-type]
        periodLine=t.period_line,
        totalLabel=t.total_label,
        notice=t.notice,
        storedName=t.stored_name,
        view=t.view,  # type: ignore[arg-type]
        actualMonths=[d.isoformat() for d in t.actual_months],
        months=[d.isoformat() for d in t.forecast_months],
        rows=[
            PlRowOut(
                id=x.id,
                label=x.label,
                level=x.level,
                parent=x.parent,
                bold=x.bold,
                kind=x.kind,  # type: ignore[arg-type]
                isCost=x.is_cost,
                account=x.account,
                ratio=list(x.ratio) if x.ratio else None,
                actual=x.actual,
                forecast=x.forecast,
                compare=x.compare,
                compareActual=x.compare_actual,
                hasStatistics=x.id == "rev" or x.account in r.forecast_accounts,
            )  # fmt: skip
            for x in t.rows
        ],
        cells={
            k: PlCellOut(
                madeOf=c.made_of,
                sameMonthLastYear=c.same_month_last_year,
                lastActual=c.last_actual,
                statistical=_stat_out(r.statistical.get(k)),
            )
            for k, c in t.cells.items()
        },
        adjustmentCells={k: [AdjustmentEffect(id=i, amount=d) for i, d in v] for k, v in t.adjustment_cells.items()},
        anomalyMonths=r.anomaly_months,
    )


@router.post("/pl", response_model=PlOut)
def post_pl(body: PlRequest, request: Request, session_id: str = Depends(sessions.require)) -> PlOut:
    with db.connection() as conn:
        DbLimiter(conn).hit(f"calc:{session_id}", 60, settings.limit_calculate_per_minute())
    ctx = context.get()
    stored = None
    if body.version is not None:
        from . import view_api  # imported here: view_api needs calc_api, which needs this module

        with db.connection() as conn:
            stored = view_api.stored_series(conn, session_id, ctx, body.version)
    result = compute_pl(
        ctx,
        stored=stored,
        stored_name=body.versionName,
        selected=body.selected,
        drivers=body.drivers,
        overrides=body.overrides,
        custom=body.custom,
        adjustments=body.adjustments,
        view=body.view,
        compare=body.compare,
        methods=body.methods,
    )
    out = to_out(result)
    writing = commentary.pl_writing(result.table, ctx.history.dims, body.compare)
    if writing:
        out.commentary = CommentaryOut(basis=writing.basis, lines=writing.lines)
    return out
