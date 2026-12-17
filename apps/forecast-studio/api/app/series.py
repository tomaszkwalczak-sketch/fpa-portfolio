"""The fixed series the pages show next to the forecast: actual months, the budget and the last published version.

Read from the database with the same rules as history.py (nothing names a month). Everything is plain numbers, so the building of the
answers (context_api.py) can be tested without a database.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .history import Actuals, key

REVENUE_SUBSCRIPTION = "4010"


@dataclass
class VersionSeries:
    """One official version's numbers over the 12 forecast months of the current window (None where the version has no month)."""

    scenario_key: int
    name: str
    as_of: date
    published_at: str | None
    aligned: bool  # the version forecasts exactly the months of the current window
    pl: dict[str, list[float | None]]
    arr_close: list[float | None]
    cash_close: list[float | None]
    headcount: list[float | None]
    fcf_with_interest: list[float | None] = field(default_factory=lambda: [None] * 12)  # FreeCashFlow as stored (Power BI's)
    interest: list[float | None] = field(default_factory=lambda: [None] * 12)


@dataclass
class ActualsCheckRow:
    region: str
    actual: float
    forecast: float


@dataclass
class ActualsCheck:
    """Subscription revenue of the as-of month by region, against what the previous official version forecast for it."""

    version_name: str
    month: date
    rows: list[ActualsCheckRow]


@dataclass
class LeadActuals:
    """The actual months BEFORE the 12-month window, back to the first month of the previous fiscal year (oldest first). They complete
    that fiscal year for the Home table: as of Nov-26 the window starts in Dec 25, so Oct 25 and Nov 25 are read here. Empty when the
    window already starts at the start of the previous fiscal year (as of Sep)."""

    months: list[date]
    pl: dict[str, list[float]]  # account code -> one value per lead month
    arr_close: list[float]
    cash_close: list[float]
    headcount: list[float]


@dataclass
class ViewSeries:
    arr_close: list[float]  # 12 actual months
    cash_close: list[float]
    headcount: list[float]
    sub_by_product: list[list[float]]  # [product][12 actual months], subscription revenue
    budget_pl: dict[str, list[float | None]]  # 24 months: the 12 actual months, then the 12 forecast months
    budget_arr: list[float | None]
    budget_cash: list[float | None]
    budget_headcount: list[float | None]
    budget_name: str
    last_published: VersionSeries | None
    actuals_check: ActualsCheck | None
    lead: LeadActuals | None = None  # None when the database does not hold every month the previous fiscal year needs
    budget_fcf_with_interest: list[float | None] = field(default_factory=lambda: [None] * 24)  # as stored (Power BI's)
    budget_interest: list[float | None] = field(default_factory=lambda: [None] * 24)
    actual_fcf_with_interest: list[float | None] = field(default_factory=lambda: [None] * 12)  # the 12 actual months, as stored
    actual_interest: list[float | None] = field(default_factory=lambda: [None] * 12)
    extra: dict[str, Any] = field(default_factory=dict)


def fiscal_year_end_year(d: date) -> int:
    """The calendar year the fiscal year of `d` ends in (fiscal year October to September: Oct-26 to Sep-27 is FY2027)."""
    return d.year + (1 if d.month >= 10 else 0)


def lead_start(first_forecast: date) -> date:
    """The first day of the previous fiscal year, counted from the fiscal year of the first forecast month (as-of + 1 month)."""
    return date(fiscal_year_end_year(first_forecast) - 2, 10, 1)


def _rows(conn, sql: str, *params: Any) -> list[tuple]:
    return [tuple(r) for r in conn.cursor().execute(sql, *params).fetchall()]


def _f(v: Any) -> float:
    return float(v) if v is not None else 0.0


def _by_month(rows: list[tuple], positions: dict[int, int], size: int) -> list[float | None]:
    out: list[float | None] = [None] * size
    for date_key, value in rows:
        if date_key in positions:
            out[positions[date_key]] = _f(value)
    return out


def load_series(conn, a: Actuals) -> ViewSeries:  # noqa: PLR0915  (a straight reading, one block per series)
    hist, fore = a.hist_months, a.forecast_months
    h_pos = {key(d): i for i, d in enumerate(hist)}
    both = [*hist, *fore]
    b_pos = {key(d): i for i, d in enumerate(both)}
    f_pos = {key(d): i for i, d in enumerate(fore)}
    first_key, last_key = key(hist[0]), key(fore[-1])
    as_of_key = key(a.as_of)

    arr = _rows(
        conn,
        "SELECT DateKey, SUM(ClosingARR) FROM [demo].[RecurringRevenue] WHERE ScenarioKey = 1 AND DateKey BETWEEN ? AND ? GROUP BY DateKey",
        first_key,
        as_of_key,
    )
    cash = _rows(
        conn, "SELECT DateKey, ClosingCash FROM [demo].[CashFlow] WHERE ScenarioKey = 1 AND DateKey BETWEEN ? AND ?", first_key, as_of_key
    )
    arr_close = [v or 0.0 for v in _by_month(arr, h_pos, 12)]
    cash_close = [v or 0.0 for v in _by_month(cash, h_pos, 12)]
    headcount = [sum(row[m + 1] for row in a.hc_series) for m in range(12)]

    sub = [[0.0] * 12 for _ in a.dims.products]
    product_ix = {r[0]: i for i, r in enumerate(_rows(conn, "SELECT ProductKey FROM [demo].[Product] ORDER BY SortOrder, ProductKey"))}
    for date_key, product_key, amount in _rows(
        conn,
        "SELECT f.DateKey, f.ProductKey, SUM(f.Amount) FROM [demo].[Financials] f JOIN [demo].[Account] x ON x.AccountKey = f.AccountKey "
        "WHERE f.ScenarioKey = 1 AND x.AccountCode = ? AND f.DateKey BETWEEN ? AND ? GROUP BY f.DateKey, f.ProductKey",
        REVENUE_SUBSCRIPTION,
        first_key,
        as_of_key,
    ):
        if date_key in h_pos and product_key in product_ix:
            sub[product_ix[product_key]][h_pos[date_key]] += _f(amount)

    # ---- budget (scenario key 2), 24 months; months the budget does not cover stay None
    budget_pl: dict[str, list[float | None]] = {acc.code: [None] * 24 for acc in a.dims.accounts}
    for date_key, code, amount in _rows(
        conn,
        "SELECT f.DateKey, x.AccountCode, SUM(f.Amount) FROM [demo].[Financials] f JOIN [demo].[Account] x ON x.AccountKey = f.AccountKey "
        "WHERE f.ScenarioKey = 2 AND f.DateKey BETWEEN ? AND ? GROUP BY f.DateKey, x.AccountCode",
        first_key,
        last_key,
    ):
        if date_key in b_pos and code in budget_pl:
            budget_pl[code][b_pos[date_key]] = _f(amount)
    budget_arr = _by_month(
        _rows(
            conn,
            "SELECT DateKey, SUM(ClosingARR) FROM [demo].[RecurringRevenue] "
            "WHERE ScenarioKey = 2 AND DateKey BETWEEN ? AND ? GROUP BY DateKey",
            first_key,
            last_key,
        ),
        b_pos,
        24,
    )
    budget_cash = _by_month(
        _rows(
            conn,
            "SELECT DateKey, ClosingCash FROM [demo].[CashFlow] WHERE ScenarioKey = 2 AND DateKey BETWEEN ? AND ?",
            first_key,
            last_key,
        ),
        b_pos,
        24,
    )
    budget_flows = _rows(
        conn,
        "SELECT DateKey, FreeCashFlow, InterestIncome FROM [demo].[CashFlow] WHERE ScenarioKey = 2 AND DateKey BETWEEN ? AND ?",
        first_key,
        last_key,
    )
    actual_flows = _rows(
        conn,
        "SELECT DateKey, FreeCashFlow, InterestIncome FROM [demo].[CashFlow] WHERE ScenarioKey = 1 AND DateKey BETWEEN ? AND ?",
        first_key,
        as_of_key,
    )
    actual_fcf = _by_month([(r[0], r[1]) for r in actual_flows], h_pos, 12)
    actual_interest = _by_month([(r[0], r[2]) for r in actual_flows], h_pos, 12)
    budget_fcf = _by_month([(r[0], r[1]) for r in budget_flows], b_pos, 24)
    budget_interest = _by_month([(r[0], r[2]) for r in budget_flows], b_pos, 24)
    budget_hc = _by_month(
        _rows(
            conn,
            "SELECT DateKey, SUM(Headcount) FROM [demo].[Headcount] WHERE ScenarioKey = 2 AND DateKey BETWEEN ? AND ? GROUP BY DateKey",
            first_key,
            last_key,
        ),
        b_pos,
        24,
    )
    name_row = _rows(conn, "SELECT Scenario FROM [rpt].[Scenario] WHERE ScenarioKey = 2")
    budget_name = str(name_row[0][0]) if name_row else "Budget"

    # ---- the last published (official) version
    last_published = load_version(conn, a, f_pos, "ORDER BY AsOfDate DESC, PublishedAtUtc DESC", None)
    # ---- the version that forecast the as-of month: the newest official version made before the as-of month
    check = None
    previous = _rows(
        conn,
        "SELECT TOP (1) ScenarioKey, Scenario FROM [rpt].[Scenario] WHERE IsOfficial = 1 AND AsOfDate < ? ORDER BY AsOfDate DESC",
        a.as_of,
    )
    if previous:
        scenario_key, version_name = previous[0]
        regions = {r[0]: r[1] for r in _rows(conn, "SELECT RegionKey, Region FROM [demo].[Region]")}
        forecast_by_region = dict(
            _rows(
                conn,
                "SELECT f.RegionKey, SUM(f.Amount) FROM [rpt].[Financials] f JOIN [rpt].[Account] x ON x.AccountKey = f.AccountKey "
                "WHERE f.ScenarioKey = ? AND x.AccountCode = ? AND f.DateKey = ? GROUP BY f.RegionKey",
                scenario_key,
                REVENUE_SUBSCRIPTION,
                as_of_key,
            )
        )
        actual_by_region = dict(
            _rows(
                conn,
                "SELECT f.RegionKey, SUM(f.Amount) FROM [demo].[Financials] f JOIN [demo].[Account] x ON x.AccountKey = f.AccountKey "
                "WHERE f.ScenarioKey = 1 AND x.AccountCode = ? AND f.DateKey = ? GROUP BY f.RegionKey",
                REVENUE_SUBSCRIPTION,
                as_of_key,
            )
        )
        rows = [
            ActualsCheckRow(regions[rk], _f(actual_by_region[rk]), _f(forecast_by_region[rk]))
            for rk in regions
            if rk in actual_by_region and rk in forecast_by_region
        ]
        if rows:
            check = ActualsCheck(str(version_name), a.as_of, rows)

    return ViewSeries(
        arr_close=arr_close,
        cash_close=cash_close,
        headcount=headcount,
        sub_by_product=sub,
        budget_pl=budget_pl,
        budget_arr=budget_arr,
        budget_cash=budget_cash,
        budget_headcount=budget_hc,
        budget_name=budget_name,
        last_published=last_published,
        actuals_check=check,
        lead=load_lead(conn, a),
        budget_fcf_with_interest=budget_fcf,
        budget_interest=budget_interest,
        actual_fcf_with_interest=actual_fcf,
        actual_interest=actual_interest,
    )


def load_lead(conn, a: Actuals) -> LeadActuals | None:
    """Reads the actual months from the start of the previous fiscal year up to the month before the window (see `LeadActuals`)."""
    months = [
        r[0]
        for r in _rows(
            conn,
            "SELECT [Date] FROM [demo].[Date] WHERE IsMonthEnd = 1 AND [Date] >= ? AND [Date] < ? ORDER BY [Date]",
            lead_start(a.forecast_months[0]),
            a.hist_months[0],
        )
    ]
    if not months:
        return LeadActuals([], {acc.code: [] for acc in a.dims.accounts}, [], [], [])
    pos = {key(d): i for i, d in enumerate(months)}
    first_key, last_key = key(months[0]), key(months[-1])
    pl: dict[str, list[float | None]] = {acc.code: [None] * len(months) for acc in a.dims.accounts}
    for date_key, code, amount in _rows(
        conn,
        "SELECT f.DateKey, x.AccountCode, SUM(f.Amount) FROM [demo].[Financials] f JOIN [demo].[Account] x ON x.AccountKey = f.AccountKey "
        "WHERE f.ScenarioKey = 1 AND f.DateKey BETWEEN ? AND ? GROUP BY f.DateKey, x.AccountCode",
        first_key,
        last_key,
    ):
        if date_key in pos and code in pl:
            pl[code][pos[date_key]] = _f(amount)
    arr = _by_month(
        _rows(
            conn,
            "SELECT DateKey, SUM(ClosingARR) FROM [demo].[RecurringRevenue] "
            "WHERE ScenarioKey = 1 AND DateKey BETWEEN ? AND ? GROUP BY DateKey",
            first_key,
            last_key,
        ),
        pos,
        len(months),
    )
    cash = _by_month(
        _rows(
            conn,
            "SELECT DateKey, ClosingCash FROM [demo].[CashFlow] WHERE ScenarioKey = 1 AND DateKey BETWEEN ? AND ?",
            first_key,
            last_key,
        ),
        pos,
        len(months),
    )
    hc = _by_month(
        _rows(
            conn,
            "SELECT DateKey, SUM(Headcount) FROM [demo].[Headcount] WHERE ScenarioKey = 1 AND DateKey BETWEEN ? AND ? GROUP BY DateKey",
            first_key,
            last_key,
        ),
        pos,
        len(months),
    )
    if any(v is None for series in (*pl.values(), arr, cash, hc) for v in series):
        return None  # a month is missing: the Home table then says it cannot show the fiscal year, instead of showing a wrong total
    return LeadActuals(
        months=months,
        pl={c: [float(v) for v in vs] for c, vs in pl.items()},  # type: ignore[arg-type]
        arr_close=[float(v) for v in arr],  # type: ignore[arg-type]
        cash_close=[float(v) for v in cash],  # type: ignore[arg-type]
        headcount=[float(v) for v in hc],  # type: ignore[arg-type]
    )


def load_version(conn, a: Actuals, f_pos: dict[int, int], order: str, only_key: int | None) -> VersionSeries | None:
    """The newest official version in `order`, or the version `only_key`, on the months of the current window."""
    where = "IsOfficial = 1" if only_key is None else f"ScenarioKey = {int(only_key)}"
    head = _rows(conn, f"SELECT TOP (1) ScenarioKey, Scenario, AsOfDate, PublishedAtUtc FROM [rpt].[Scenario] WHERE {where} {order}")
    if not head:
        return None
    scenario_key, name, as_of, published = head[0]
    first_key, last_key = key(a.forecast_months[0]), key(a.forecast_months[-1])
    pl: dict[str, list[float | None]] = {acc.code: [None] * 12 for acc in a.dims.accounts}
    seen: set[int] = set()
    for date_key, code, amount in _rows(
        conn,
        "SELECT f.DateKey, x.AccountCode, SUM(f.Amount) FROM [rpt].[Financials] f JOIN [rpt].[Account] x ON x.AccountKey = f.AccountKey "
        "WHERE f.ScenarioKey = ? AND f.DateKey BETWEEN ? AND ? GROUP BY f.DateKey, x.AccountCode",
        scenario_key,
        first_key,
        last_key,
    ):
        if date_key in f_pos and code in pl:
            pl[code][f_pos[date_key]] = _f(amount)
            seen.add(date_key)
    arr = _by_month(
        _rows(
            conn,
            "SELECT DateKey, SUM(ClosingARR) FROM [rpt].[RecurringRevenue] "
            "WHERE ScenarioKey = ? AND DateKey BETWEEN ? AND ? GROUP BY DateKey",
            scenario_key,
            first_key,
            last_key,
        ),
        f_pos,
        12,
    )
    cash = _by_month(
        _rows(
            conn,
            "SELECT DateKey, ClosingCash FROM [rpt].[CashFlow] WHERE ScenarioKey = ? AND DateKey BETWEEN ? AND ?",
            scenario_key,
            first_key,
            last_key,
        ),
        f_pos,
        12,
    )
    flows = _rows(
        conn,
        "SELECT DateKey, FreeCashFlow, InterestIncome FROM [rpt].[CashFlow] WHERE ScenarioKey = ? AND DateKey BETWEEN ? AND ?",
        scenario_key,
        first_key,
        last_key,
    )
    hc = _by_month(
        _rows(
            conn,
            "SELECT DateKey, SUM(Headcount) FROM [rpt].[Headcount] WHERE ScenarioKey = ? AND DateKey BETWEEN ? AND ? GROUP BY DateKey",
            scenario_key,
            first_key,
            last_key,
        ),
        f_pos,
        12,
    )
    return VersionSeries(
        scenario_key=int(scenario_key),
        name=str(name),
        as_of=as_of,
        published_at=published.isoformat() if published is not None else None,
        aligned=len(seen) == 12,
        pl=pl,
        arr_close=arr,
        cash_close=cash,
        headcount=hc,
        fcf_with_interest=_by_month([(r[0], r[1]) for r in flows], f_pos, 12),
        interest=_by_month([(r[0], r[2]) for r in flows], f_pos, 12),
    )
