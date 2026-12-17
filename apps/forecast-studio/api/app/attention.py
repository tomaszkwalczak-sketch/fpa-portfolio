"""The "Needs attention" rules of the Home page (FORECAST_STUDIO.md sections 4.8 and 5.1).

Seven rules. Four need only the draft and the history (actuals miss, covenant breach, unusual driver, overlap) and run on live data.
Three need the statistical baseline (anomaly, statistics gap, baseline fallback). Since milestone 4.2a they run on the latest run of
the baseline job: `baseline.summary` fills `ModelRunSummary` from plan.ModelRun. When there is no usable run yet the summary is None and
those three rules stay silent (they are also proved on fixtures in tests/test_attention.py).

Every sentence and every number here is made by code. Items are returned in a fixed order: red first, then amber, then info.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from engine.calculate import ScenarioResult, apply_preset
from engine.drivers import Adjustment, Drivers
from engine.state import Dimensions

from . import compare
from .compare import STATISTICS_GAP_PCT
from .series import ActualsCheck

ACTUALS_MISS_PCT = 3.0  # subscription revenue of the last actual month against the previous official version
UNUSUAL_DRIVER_SHARE = 0.25  # a retention rate more than 25% away from its default, with no comment

RED, AMBER, INFO = "red", "amber", "info"
_ORDER = {RED: 0, AMBER: 1, INFO: 2}


@dataclass(frozen=True)
class AttentionItem:
    id: str
    severity: str  # red = covenant breach (cannot be acknowledged), amber = review (acknowledge with a comment), info
    text: str
    target: dict[str, str | int]  # where a click goes: page and, where it applies, scenario, row, month, region


@dataclass(frozen=True)
class ModelRunSummary:
    """What the three statistical rules need from the latest baseline run (filled from plan.ModelRun by baseline.summary)."""

    statistical_revenue: list[float]  # 12 months, the selected method of the revenue series
    band_low: list[float]  # 80% band
    band_high: list[float]
    series_count: int
    fallback_series: int
    primary_method: str
    fallback_method: str
    series_statistics: dict[str, float] = field(default_factory=dict)  # 12-month statistics of each revenue series, by series key


def month_label(d: date) -> str:
    return f"{calendar.month_abbr[d.month]} {d.year % 100:02d}"


def money(v: float) -> str:
    return f"{'−' if v < 0 else ''}€{abs(v) / 1e6:,.2f}M"


def _pct(v: float) -> str:
    return f"{abs(v):.1f}%"


# ----------------------------------------------------------------------------- the seven rules


def actuals_miss(check: ActualsCheck | None, regions: Sequence[str] = ()) -> list[AttentionItem]:
    """The latest actual month's subscription revenue in any region differs by more than 3% from what the previous official
    version forecast for that month. Click: that region's new-business drivers (the P&L has no region view; without the list of
    regions the click goes to the P&L)."""
    if check is None:
        return []
    out = []
    for row in check.rows:
        if row.forecast <= 0:
            continue
        diff = (row.actual / row.forecast - 1) * 100
        if abs(diff) > ACTUALS_MISS_PCT:
            side = "below" if diff < 0 else "above"
            target: dict[str, str | int] = (
                {"page": "drivers", "tab": "revenue", "region": list(regions).index(row.region), "field": "newbiz"}
                if row.region in regions
                else {"page": "pl"}
            )
            out.append(
                AttentionItem(
                    f"act-{row.region}",
                    AMBER,
                    f"{month_label(check.month)} actuals: {row.region} subscription revenue was {_pct(diff)} {side} {check.version_name}",
                    target,
                )
            )
    return out


def anomalies(revenue: list[float], model: ModelRunSummary | None) -> list[int]:
    """Forecast months whose revenue is outside the statistical 80% band of the selected baseline method."""
    if model is None:
        return []
    return [m for m, v in enumerate(revenue) if v < model.band_low[m] or v > model.band_high[m]]


def anomaly(selected: ScenarioResult, months: list[date], model: ModelRunSummary | None) -> list[AttentionItem]:
    bad = anomalies(selected.revenue, model)
    if not bad:
        return []
    n = len(bad)
    return [
        AttentionItem(
            "anomaly",
            AMBER,
            f"{n} forecast {'months are' if n > 1 else 'month is'} outside the statistical range "
            f"({', '.join(month_label(months[m]) for m in bad)})",
            {"page": "pl", "scenario": selected.id, "row": "rev", "month": bad[0]},
        )
    ]


def covenant_breach(results: dict[str, ScenarioResult]) -> list[AttentionItem]:
    """Any scenario breaks a covenant in any test quarter. Red: it cannot be acknowledged. Click: Cash with that scenario selected."""
    out = []
    for sid, r in results.items():
        bad = next((c for c in r.covenants if not c.ok), None)
        if bad is None:
            continue
        if not bad.liquidity_ok:
            why = f"minimum liquidity {money(bad.min_cash)}, limit {money(bad.min_liquidity)}"
        elif not bad.ltm_ok and bad.min_ltm_ebitda is not None:
            why = f"EBITDA last 12 months {money(bad.ltm_ebitda)}, limit {money(bad.min_ltm_ebitda)}"
        else:
            why = f"net leverage above {bad.max_net_leverage:.1f}"
        out.append(
            AttentionItem(
                f"cov-{sid}",
                RED,
                f"{r.name} scenario breaks a covenant at the {month_label(bad.test_date)} test ({why})",
                {"page": "cash", "scenario": sid},
            )
        )
    return out


ALIGN_NOTE = "Aligned to statistics:"  # written by app/align.py into a region's note
_ALIGN_NOTE_RE = re.compile(r"\s*" + ALIGN_NOTE + r" new business x [0-9]+(\.[0-9]+)?\.")


def own_comment(note: str) -> str:
    """The visitor's own words in a region note: the sentence the Align button adds does not explain a rate."""
    return _ALIGN_NOTE_RE.sub("", note).strip()


def unusual_drivers(
    drivers: Drivers, defaults: Drivers, dims: Dimensions, scenario: str = "base", name: str = "Base"
) -> list[AttentionItem]:
    """A retention rate (churn, expansion, contraction) more than 25% away from its reference, with no comment on the region.
    The reference is the last 12 months for Base; for Upside and Downside with drivers of their own it is the unchanged preset,
    so the preset's own multipliers never raise a note."""
    out = []
    for r, (g, d) in enumerate(zip(drivers.regions, defaults.regions, strict=True)):
        for attr, label in (("churnA", "churn"), ("expA", "expansion"), ("contrA", "contraction")):
            base, now = getattr(d, attr), getattr(g, attr)
            if base == 0:
                continue
            share = (now - base) / base
            if abs(share) > UNUSUAL_DRIVER_SHARE and not own_comment(g.note):
                side = "above" if share > 0 else "below"
                if scenario == "base":
                    key, who, against = f"drv-{r}-{attr}", "", "the last 12 months"
                else:
                    key, who, against = f"drv-{scenario}-{r}-{attr}", f"{name}: ", f"the unchanged {name} preset"
                out.append(
                    AttentionItem(
                        key,
                        AMBER,
                        f"{who}{dims.regions[r]} {label} of {now:.1f}% a year is {round(abs(share) * 100)}% {side} "
                        f"{against} ({base:.1f}%), with no comment",
                        {"page": "drivers", "tab": "revenue", "region": r, "scenario": scenario, "field": attr},
                    )
                )
    return out


def statistics_gap(selected: ScenarioResult, model: ModelRunSummary | None, dims: Dimensions | None = None) -> list[AttentionItem]:
    """Driver-based revenue against the statistical revenue over the 12 months, flagged above 3%. Click: Baseline, on the revenue series
    where the drivers and the statistics are furthest apart (in euros), so the page shows the place the gap comes from."""
    if model is None:
        return []
    stat = sum(model.statistical_revenue)
    if stat <= 0:
        return []
    gap = (sum(selected.revenue) - stat) / stat * 100
    if abs(gap) <= STATISTICS_GAP_PCT:
        return []
    sign = "+" if gap > 0 else "−"
    target: dict[str, str | int] = {"page": "baseline"}
    if dims is not None and model.series_statistics:
        apart = {
            key: abs(sum(compare.driver_values(selected.operating, dims, key)) - expected)
            for key, expected in model.series_statistics.items()
        }
        target["series"] = max(apart, key=lambda k: apart[k])
    return [AttentionItem("gap", AMBER, f"Driver-based revenue is {sign}{abs(gap):.1f}% vs the statistical forecast", target)]


def overlaps(adjustments: list[Adjustment], accounts: dict[str, str], months: list[date]) -> list[AttentionItem]:
    """Two active adjustments that change the same account in the same month (section 4.8). Click: Adjustments."""
    active = [a for a in adjustments if a.on]
    seen: set[tuple[str, int]] = set()
    out = []
    for i, first in enumerate(active):
        for second in active[i + 1 :]:
            if first.acc != second.acc:
                continue
            for m in sorted(first.touched() & second.touched()):
                if (first.acc, m) in seen:
                    continue
                seen.add((first.acc, m))
                name = f"{first.acc} {accounts.get(first.acc, '')}".strip()
                out.append(
                    AttentionItem(
                        f"ov-{first.acc}-{m}",
                        AMBER,
                        f"Two adjustments both change {name} in {month_label(months[m])}",
                        {"page": "adjust", "acc": first.acc, "at": m},
                    )
                )
    return out


def baseline_fallback(model: ModelRunSummary | None) -> list[AttentionItem]:
    """The nightly run used a fallback method for some series (information only). Click: Baseline."""
    if model is None or model.fallback_series <= 0:
        return []
    return [
        AttentionItem(
            "fallback",
            INFO,
            f"{model.primary_method} could not fit {model.fallback_series} of {model.series_count} series. "
            f"{model.fallback_method} was used for them.",
            {"page": "baseline"},
        )
    ]


# ----------------------------------------------------------------------------- all rules


@dataclass
class AttentionInput:
    results: dict[str, ScenarioResult]
    selected: str
    drivers: Drivers
    defaults: Drivers
    dims: Dimensions
    adjustments: list[Adjustment]
    months: list[date]
    actuals_check: ActualsCheck | None = None
    model: ModelRunSummary | None = None
    accounts: dict[str, str] = field(default_factory=dict)
    overrides: dict[str, Drivers] = field(default_factory=dict)  # Upside and Downside with drivers of their own


def build_items(i: AttentionInput) -> list[AttentionItem]:
    selected = i.results[i.selected]
    items = [
        *actuals_miss(i.actuals_check, i.dims.regions),
        *anomaly(selected, i.months, i.model),
        *covenant_breach(i.results),
        *unusual_drivers(i.drivers, i.defaults, i.dims),
        *(
            item
            for sid, own in i.overrides.items()
            for item in unusual_drivers(own, apply_preset(i.defaults, sid), i.dims, sid, i.results[sid].name)
        ),
        *statistics_gap(selected, i.model, i.dims),
        *overlaps(i.adjustments, i.accounts, i.months),
        *baseline_fallback(i.model),
    ]
    return sorted(items, key=lambda item: _ORDER[item.severity])  # stable: the rule order is kept inside a severity
