"""Forecast value added (FORECAST_STUDIO.md section 5.8): did each step make the forecast more accurate?

Pure code over the rows of rpt.ForecastAccuracy. The error is the same WAPE Power BI shows: the sum of the absolute misses divided by
the sum of the actuals. Every number and sentence of the Accuracy tab is made here.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .schemas import AccuracyMetricOut, AccuracyStepOut

MIN_MONTHS = 3
METRICS = (("Revenue", "revenue"), ("EBITDA", "EBITDA"), ("ARR", "ARR"))
STEPS = (("naive", "Naive"), ("statistical", "Statistical"), ("driversOnly", "Drivers only"), ("final", "Final"))
MADE_BY = ("the statistical models", "the business drivers", "the adjustments")  # what turns one step into the next


@dataclass(frozen=True)
class Row:
    """One official version, one metric, one month that has since become actual."""

    version_id: int
    as_of: date
    metric: str
    month: int  # DateKey
    forecasts: tuple[float, float, float, float]  # in the order of STEPS
    actual: float


def months_of(rows: Sequence[Row], version_id: int) -> list[int]:
    return sorted({r.month for r in rows if r.version_id == version_id})


def scored_version(rows: Sequence[Row]) -> int | None:
    """The latest version with at least three months that are now actual."""
    ready = {(r.as_of, r.version_id) for r in rows if len(months_of(rows, r.version_id)) >= MIN_MONTHS}
    return max(ready)[1] if ready else None


def _one_decimal(value: float) -> float:
    return float(Decimal(repr(value)).quantize(Decimal("0.1"), ROUND_HALF_UP))


def wape(rows: Sequence[Row], step: int) -> float | None:
    """Per cent, not rounded. None when there is nothing to divide by."""
    total = sum(abs(r.actual) for r in rows)
    return None if not total else sum(abs(r.forecasts[step] - r.actual) for r in rows) / total * 100


def _effect(made_by: str, change: float, what: str) -> str:
    if change == 0:
        return f"{made_by} changed nothing"
    return f"{made_by} {'cut' if change < 0 else 'raised'} {what} by {abs(change):.1f}pp"


def sentence(word: str, steps: Sequence[AccuracyStepOut]) -> str:
    """Two sentences, each with one kind of number: the errors in per cent, then the steps in percentage points."""
    naive, final = steps[0].wape, steps[-1].wape
    effects = [
        _effect(made_by, s.change, "it" if i else "the miss")  # type: ignore[arg-type]
        for i, (made_by, s) in enumerate(zip(MADE_BY, steps[1:], strict=True))
    ]
    first = f"On average the published forecast missed {word} by {final:.1f}%; the naive benchmark missed it by {naive:.1f}%."
    return f"{first} Step by step: {effects[0]}, {effects[1]} and {effects[2]}."


def metric(rows: Sequence[Row], name: str, word: str) -> AccuracyMetricOut | None:
    mine = [r for r in rows if r.metric == name]
    errors = [wape(mine, i) for i in range(len(STEPS))]
    if any(e is None for e in errors):
        return None
    shown = [_one_decimal(e) for e in errors]  # type: ignore[arg-type]
    steps = [
        AccuracyStepOut(id=step_id, label=label, wape=shown[i], change=None if i == 0 else _one_decimal(shown[i] - shown[i - 1]))
        for i, (step_id, label) in enumerate(STEPS)
    ]  # the changes are between the printed errors, so the waterfall adds up on screen
    return AccuracyMetricOut(metric=name, steps=steps, summary=sentence(word, steps))
