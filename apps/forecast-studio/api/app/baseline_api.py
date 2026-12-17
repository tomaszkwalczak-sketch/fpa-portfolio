"""GET /baseline (the Baseline page) and POST /baseline/compare (one series against the drivers behind it).

The numbers come from the latest run of the baseline job (app/baseline.py) and from the engine; every sentence is written here by code.
"""

from __future__ import annotations

import calendar
from datetime import date

from fastapi import APIRouter, Depends, Query

from engine.calculate import PRESETS
from engine.core import apply_adjustments, run_operations

from . import baseline, compare, context, db, sessions, settings
from .errors import ApiError
from .pl_api import drivers_of
from .ratelimit import DbLimiter
from .schemas import (
    BaselineMethodOut,
    BaselineOut,
    BaselineSeriesItem,
    BaselineSeriesOut,
    CompareOut,
    CompareRequest,
    LeverOut,
)

router = APIRouter()
LUMPY_WAPE = 25.0  # a series whose best method still misses by more than this is hard to time month by month
NOT_YET = "The baseline will be available after tonight's run."

DESCRIPTIONS = {
    "AutoETS": "Learns the trend and the yearly pattern, giving recent months more weight.",
    "Ensemble": "The average of exponential smoothing, ARIMA and Theta. Rarely the best, rarely bad.",
    "Theta": "Separates the long-term trend from short-term swings.",
    "AutoARIMA": "Finds how each month follows from the previous ones. Needs long history.",
    "SeasonalNaive": "Repeats the same month from last year.",
}


def _month(iso_or_date: str | date) -> str:
    d = date.fromisoformat(iso_or_date) if isinstance(iso_or_date, str) else iso_or_date
    return f"{calendar.month_abbr[d.month]} {d.year % 100:02d}"


def _signed(value: float) -> str:
    text = f"{abs(value):.1f}%"
    return text if float(f"{abs(value):.1f}") == 0 else f"{'+' if value > 0 else '−'}{text}"


def fmt(v: float) -> str:
    """Money in the summary sentences, one style: €973K below a million, €1.11M up to ten million, €33.3M above."""
    sign = "−" if v < 0 else ""
    a = abs(v)
    if a >= 9_995_000:
        return f"{sign}€{a / 1e6:.1f}M"
    if a >= 999_500:
        return f"{sign}€{a / 1e6:.2f}M"
    if a >= 1e3:
        return f"{sign}€{round(a / 1e3)}K"
    return f"{sign}€{round(a)}"


def _range(lo: float, hi: float) -> tuple[str, str]:
    """Both ends of a range; in thousands when the short form would print the same figure twice (€1.11M and €1.11M)."""
    a, b = fmt(lo), fmt(hi)
    return (a, b) if a != b or lo == hi else (f"€{lo / 1e3:,.0f}K", f"€{hi / 1e3:,.0f}K")


def benchmark_text(mase: float | None) -> str:
    """The error compared with repeating the last actual month (the Naive benchmark)."""
    if mase is None:
        return "no comparison"
    percent = round(abs(1 - mase) * 100)
    if percent == 0:
        return "same error"
    return f"{percent}% {'smaller' if mase < 1 else 'larger'} error"


def _test_text(row: baseline.MethodRow, who: str = "it") -> str:
    if row.wape is None:
        return "The 6-month test had no actuals to compare with."
    test = f"In the 6-month test {who} missed reality by {row.wape:.1f}% on average"
    if row.mase is not None:
        words = benchmark_text(row.mase)  # "20% smaller error", "114% larger error" or "same error"
        compared = "the same error as" if words == "same error" else f"a {words} than"
        test += f", {compared} repeating the last actual month (the Naive benchmark)"
    return test + "."


def sentence(method: str, series_label: str, today: float, row: baseline.MethodRow) -> str:
    """The summary under the chart (FORECAST_STUDIO.md section 5.2)."""
    lead = {"SeasonalNaive": "Repeating last year", "Ensemble": "The ensemble"}.get(method, baseline.METHOD_NAMES[method])
    end = row.forecast[-1]
    low, high = _range(row.lo[-1], row.hi[-1])
    move = f"{lead} expects {series_label} to move from {fmt(today)} a month today to {fmt(end)} by {_month(row.months[-1])}"
    if today > 0:
        move += f" ({_signed((end / today - 1) * 100)})"
    if method == "Ensemble":
        spread = f"Its approximate 80% range for that month is {low} to {high}."
    else:
        spread = f"80% chance it lands between {low} and {high}."
    return f"{move}. {spread} {_test_text(row)}"


def lumpy_sentence(series_label: str, last_year: list[float], best: baseline.MethodRow, chosen: baseline.MethodRow) -> str:
    """For a lumpy series a single month says little: the last year's average and total, then the next year's total and the range.

    It always names the most accurate method; when the draft uses another one, that method's total follows in a short clause.
    """
    n = len(last_year) or 1
    spent = sum(last_year)
    past = (
        f"{series_label[:1].upper()}{series_label[1:]} averaged {fmt(spent / n)} a month over the last {n} months ({fmt(spent)} in total)."
    )
    total = sum(best.forecast)
    low, high = _range(min(best.lo), max(best.hi))
    kind = "approximate 80% range" if best.method == "Ensemble" else "80% range"
    ahead = (
        f"The most accurate method ({baseline.METHOD_NAMES[best.method]}) expects {fmt(total)} in total over the next "
        f"{len(best.forecast)} months ({fmt(total / len(best.forecast))} a month); single months range from {low} to {high} ({kind})."
    )
    if chosen.method != best.method:
        ahead += f" Your draft uses {baseline.METHOD_NAMES[chosen.method]}: {fmt(sum(chosen.forecast))} in total."
    return f"{past} {ahead} {_test_text(best, 'the most accurate method')}"


def series_label(account_name: str, region: str) -> str:
    return f"{account_name.lower()} across all regions" if region == baseline.ALL_REGIONS else f"{account_name.lower()} in {region}"


def _items(ctx: context.Context, data: baseline.ModelRunData) -> list[BaselineSeriesItem]:
    """Every series of the run, revenue first, accounts in code order, regions in the database's order (an account with regional
    drivers has one series per region, every other account one for all regions)."""
    dims = ctx.history.dims
    out = []
    for account in dims.accounts:
        for region in dims.regions if account.code in baseline.REGIONAL_ACCOUNTS else [baseline.ALL_REGIONS]:
            key = baseline.series_key(account.code, region)
            run = data.series.get(key)
            if run is None:
                continue
            fallbacks = [
                f"{baseline.METHOD_NAMES[m.method]} could not fit; {baseline.METHOD_NAMES.get(m.fallback_method or '', m.fallback_method)} "
                "was used."
                for m in run.methods.values()
                if m.fallback_used
            ]
            out.append(
                BaselineSeriesItem(
                    key=key,
                    account=account.code,
                    accountName=account.name,
                    region=region,
                    label=f"{account.name} · {region}",
                    best=run.best().method,  # type: ignore[arg-type]
                    fallbacks=fallbacks,
                )
            )
    return out


def series_out(data: baseline.ModelRunData, item: BaselineSeriesItem) -> BaselineSeriesOut:
    run = data.series[item.key]
    history = data.history.get(item.key, [0.0] * len(data.history_months))
    today = history[-1] if history else 0.0
    label = series_label(item.accountName, item.region)
    fallback_counts: dict[str, int] = {}
    for s in data.series.values():
        for m in s.methods.values():
            if m.fallback_used:
                fallback_counts[m.method] = fallback_counts.get(m.method, 0) + 1
    best = run.best()
    lumpy = best.wape is not None and best.wape > LUMPY_WAPE
    methods = [
        BaselineMethodOut(
            method=m.method,  # type: ignore[arg-type]
            name=baseline.METHOD_NAMES[m.method],
            description=DESCRIPTIONS[m.method],
            wape=m.wape,
            bias=m.bias,
            mase=m.mase,
            biasText=baseline.tilt(m.bias) + ("" if m.bias is None else f" ({_signed(m.bias)})"),
            benchmarkText=benchmark_text(m.mase),
            fallbackText=(
                f"Could not be fitted here: {baseline.METHOD_NAMES.get(m.fallback_method or '', m.fallback_method)} stands in."
                if m.fallback_used
                else None
            ),
            fallbackSeries=fallback_counts.get(m.method, 0),
            best=m.is_selected,
            summary=lumpy_sentence(label, history[-12:], best, m) if lumpy else sentence(m.method, label, today, m),
            backtest=m.backtest,
            forecast=m.forecast,
            low=m.lo,
            high=m.hi,
        )
        for m in run.methods.values()
    ]
    any_row = next(iter(run.methods.values()))
    return BaselineSeriesOut(
        key=item.key,
        label=item.label,
        historyMonths=[d.isoformat() for d in data.history_months],
        history=history,
        testMonths=any_row.backtest_months,
        months=any_row.months,
        historyLength=run.history_months,
        shortHistory=run.history_months < 24,
        lumpyNote=(
            f"This series is lumpy (even the best method missed by {best.wape:.0f}% in the test): read the range, not single months."
            if lumpy
            else None
        ),
        methods=methods,
    )


def _limit(session_id: str) -> None:
    with db.connection() as conn:
        DbLimiter(conn).hit(f"calc:{session_id}", 60, settings.limit_calculate_per_minute())


@router.get("/baseline", response_model=BaselineOut)
def get_baseline(series: str | None = Query(default=None, max_length=60), session_id: str = Depends(sessions.require)) -> BaselineOut:
    _limit(session_id)
    ctx = context.get()
    data = ctx.baseline
    if data is None:
        return BaselineOut(available=False, message=NOT_YET)
    items = _items(ctx, data)
    if not items:
        return BaselineOut(available=False, message=NOT_YET)
    item = items[0] if series is None else next((i for i in items if i.key == series), None)
    if item is None:
        raise ApiError(422, "invalid_input", f"There is no baseline series called {series}.")
    return BaselineOut(
        available=True,
        runAt=data.run_at.isoformat() + "Z",
        seriesCount=len(items),
        series=items,
        selected=series_out(data, item),
    )


# ----------------------------------------------------------------------------- one series against its drivers (4.10e2)


def _scenario_name(body: CompareRequest) -> str:
    if body.selected in PRESETS:
        return PRESETS[body.selected]["name"]
    for c in body.custom:
        if c.id == body.selected:
            return c.name
    raise ApiError(422, "invalid_input", f"There is no scenario called {body.selected}.")


def _lever_out(
    lever: compare.Lever, ctx: context.Context, drivers, key: str, label: str, statistics: float
) -> LeverOut | None:  # noqa: ANN001
    now = lever.read(drivers)
    solution = compare.solve(lever, ctx.history, drivers, key, statistics)
    if solution is None:
        return None
    now_text = lever.show(drivers, now)
    if solution.value is None:
        side = "above" if solution.stays == "above" else "below"
        sentence = (
            f"No value of this driver closes the gap: even with {lever.inline} at {lever.show(drivers, solution.at)}, "
            f"your drivers would give {fmt(solution.best)}, still {side} statistics. Another driver would have to change."
        )
        return LeverOut(
            label=lever.label, now=now, needed=None, nowText=now_text, neededText=None, changePct=None, sentence=sentence,
            target=lever.target,
        )
    needed_text = lever.show(drivers, solution.value)
    change = (solution.value / now - 1) * 100 if now > 0 else None
    sentence = f"For your drivers to match statistics, {lever.inline} would have to go from {now_text} to {needed_text}."
    return LeverOut(
        label=lever.label, now=now, needed=solution.value, nowText=now_text, neededText=needed_text, changePct=change, sentence=sentence,
        target=lever.target,
    )  # fmt: skip


def headline(verdict: str, gap: float, inside_range: bool = True) -> str:
    """The conclusion, said plainly (FORECAST_STUDIO.md section 5.2). The words follow the range as well as the gap."""
    size = f"{abs(gap):.1f}%"
    side = "above" if gap > 0 else "below"
    if verdict == "agree":
        return "Your drivers and statistics agree."
    if verdict == "plausible" and not inside_range:
        return (
            f"Your drivers are plausible: {size} {side} statistics, just {side} the statistical range but within the "
            f"{compare.STATISTICS_GAP_PCT:g}% line."
        )
    if verdict == "plausible":
        return f"Your drivers are plausible: {size} {side} statistics, inside the statistical range."
    if verdict == "high":
        return f"Your drivers look high: {size} above statistics, and above the statistical range."
    return f"Your drivers look low: {size} below statistics, and below the statistical range."


def compare_series(ctx: context.Context, body: CompareRequest) -> CompareOut:
    data = ctx.baseline
    if data is None:
        raise ApiError(422, "invalid_input", NOT_YET)
    if body.series not in data.series:
        raise ApiError(422, "invalid_input", f"There is no baseline series called {body.series}.")
    name = _scenario_name(body)
    drivers = drivers_of(body.selected, body.drivers or ctx.defaults, dict(body.overrides), body.custom)
    try:
        op = run_operations(ctx.history, drivers)
    except ValueError as exc:
        raise ApiError(422, "invalid_input", f"The drivers do not fit the data: {exc}") from exc
    key = body.series
    row = data.chosen(key, body.methods)
    stat, low, high = sum(row.forecast), sum(row.lo), sum(row.hi)
    mine = sum(compare.driver_values(op, ctx.history.dims, key))
    gap = (mine - stat) / stat * 100 if abs(stat) >= 1 else 0.0
    verdict = compare.verdict(gap, mine, low, high)
    head = headline(verdict, gap, low <= mine <= high)
    label = series_label(ctx.history.dims.account(key.split(":", 1)[0]).name, key.split(":", 1)[1])
    lo_text, hi_text = _range(low, high)
    detail = (
        f"Over the next 12 months statistics expects {fmt(stat)} for {label} (80% range {lo_text} to {hi_text}); "
        f"your drivers give {fmt(mine)}."
    )
    tilt = baseline.tilt(row.bias)
    shows = "shows " if tilt.startswith("no ") else ""
    size = "" if row.bias is None else f" ({_signed(row.bias)})"
    bias = f"In the 6-month test this method {shows}{tilt}{size}."
    code = key.split(":", 1)[0]
    adjusted, _ = apply_adjustments(op.pl, body.adjustments)
    moved = sum(adjusted[code]) - sum(op.pl[code])
    note = (
        f"Your adjustments change this account by {fmt(moved)} in these 12 months. They are not included here: this holds the "
        "statistics against the drivers only."
        if abs(moved) >= 1
        else None
    )
    lever = None
    if verdict != "agree":
        found = compare.lever_for(ctx.history.dims, key)
        lever = None if found is None else _lever_out(found, ctx, drivers, key, label, stat)
    return CompareOut(
        series=key, label=label, scenario=body.selected, scenarioName=name, statistics=stat, low=low, high=high, drivers=mine,
        gapPct=gap, verdict=verdict, headline=head, detail=detail, biasText=bias, adjustmentsNote=note, lever=lever,
    )  # fmt: skip


@router.post("/baseline/compare", response_model=CompareOut)
def post_compare(body: CompareRequest, session_id: str = Depends(sessions.require)) -> CompareOut:
    _limit(session_id)
    return compare_series(context.get(), body)
