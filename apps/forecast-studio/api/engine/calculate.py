"""calculate(): the one entry point of the engine (FORECAST_STUDIO.md section 4).

    calculate(history, drivers, adjustments, settings) -> ScenarioResult          one scenario
    calculate_all(history, draft, settings)           -> dict[str, ScenarioResult]   every scenario of a draft

No database, no clock, no randomness: the same inputs always give the same result.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .core import apply_adjustments, ebitda, rev_total, run_cash, run_operations
from .drivers import Adjustment, Drivers
from .kpis import CovenantTest, Kpis, covenants, kpis
from .state import CashResult, EngineSettings, HistoryState, Operating

# 1.1.0 (4.10j): the January price increase reaches the January renewals only (core.JANUARY_RENEWAL_SHARE).
# 1.2.0 (4.11a): default hiring keeps fractions of people (app/defaults.py); customer collection follows the measured days (app/history.py).
ENGINE_VERSION = "1.2.0"

# Scenario presets (FORECAST_STUDIO.md section 5.5). Fixed in code (owner decision, milestone 4.5): no visitor or setting changes them.
PRESETS: dict[str, dict] = {
    "base": {"name": "Base", "nb": 1.0, "churn": 1.0, "exp": 1.0, "fx_end": None},
    "up": {"name": "Upside", "nb": 1.15, "churn": 0.85, "exp": 1.1, "fx_end": None},
    "down": {"name": "Downside", "nb": 0.70, "churn": 1.6, "exp": 0.8, "fx_end": 1.20},
}


def apply_preset(base: Drivers, scenario_id: str) -> Drivers:
    """Base drivers with a preset's multipliers: new business, churn and expansion (and the dollar for Downside)."""
    p = PRESETS[scenario_id]
    d = base.model_copy(deep=True)
    for g in d.regions:
        g.nb *= p["nb"]
        g.monthly = [v * p["nb"] for v in g.monthly]
        g.pipe.created = [v * p["nb"] for v in g.pipe.created]
        g.churnA *= p["churn"]
        g.expA *= p["exp"]
    if p["fx_end"] is not None:
        d.fx.end = p["fx_end"]
    return d


@dataclass
class ScenarioResult:
    id: str
    name: str
    operating: Operating  # before adjustments
    pl: dict[str, list[float]]  # after adjustments
    adjustment_cells: dict[tuple[str, int], list[tuple[int, float]]]
    cash: CashResult
    kpis: Kpis
    covenants: list[CovenantTest]
    revenue: list[float]
    ebitda: list[float]
    flags: list[str] = field(default_factory=list)


def calculate(
    history: HistoryState,
    drivers: Drivers,
    adjustments: list[Adjustment],
    settings: EngineSettings,
    scenario_id: str = "base",
    name: str | None = None,
) -> ScenarioResult:
    op = run_operations(history, drivers)
    pl, cells = apply_adjustments(op.pl, adjustments)
    cash = run_cash(history, pl, op, settings)
    flags = list(op.flags)
    if any(v < 0 for values in pl.values() for v in values):  # an adjustment pushed a line below zero (section 4.5)
        flags.append("negative_line")
    return ScenarioResult(
        id=scenario_id,
        name=name or PRESETS.get(scenario_id, {}).get("name", scenario_id),
        operating=op,
        pl=pl,
        adjustment_cells=cells.cells,
        cash=cash,
        kpis=kpis(history, pl, op, cash),
        covenants=covenants(history, pl, cash, settings),
        revenue=rev_total(history, pl),
        ebitda=ebitda(history, pl),
        flags=sorted(set(flags)),
    )


def calculate_all(
    history: HistoryState,
    base: Drivers,
    adjustments: list[Adjustment],
    settings: EngineSettings,
    overrides: dict[str, Drivers] | None = None,
    custom: list[tuple[str, str, Drivers]] | None = None,
) -> dict[str, ScenarioResult]:
    """Base, Upside and Downside (a preset of the base drivers unless the draft stores its own drivers for it), then
    the custom scenarios (id, name, drivers), for example the AI scenarios of milestone 4.8."""
    overrides = overrides or {}
    out: dict[str, ScenarioResult] = {}
    for sid in PRESETS:
        drivers = overrides.get(sid) or (base if sid == "base" else apply_preset(base, sid))
        out[sid] = calculate(history, drivers, adjustments, settings, sid)
    for sid, name, drivers in custom or []:
        out[sid] = calculate(history, drivers, adjustments, settings, sid, name)
    return out
