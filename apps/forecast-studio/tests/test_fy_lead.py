"""The fiscal-year view of Home (FORECAST_STUDIO.md section 11 item 15): the actual months before the 12-month window, and the FY outlook
against the SQL definition Power BI uses (powerbi/tests/verify_numbers.py: `outlook`, `bud_*`).

Needs FinanceHub (marker `db`); the aligned case (as of a September) uses FinanceHub_seed and skips if it does not exist.
"""

from __future__ import annotations

import re
from datetime import date

import pytest

from app import history, series
from app.context_api import build_context
from app.series import lead_start

pytestmark = pytest.mark.db


def _connect(database: str | None = None):
    import pyodbc

    from app import db, settings

    if database is None:
        return db.connect()
    return pyodbc.connect(re.sub(r"Database=[^;]+", f"Database={database}", settings.connection_string(), count=1), timeout=60)


@pytest.fixture(scope="module")
def main_db():
    conn = _connect()
    yield conn
    conn.close()


@pytest.fixture(scope="module")
def seed_db():
    try:
        conn = _connect("FinanceHub_seed")
    except Exception:
        pytest.skip("FinanceHub_seed does not exist here (python database/tools/build_seed_db.py --name FinanceHub_seed)")
    yield conn
    conn.close()


def context_of(conn):
    a = history.load_actuals(conn)
    s = series.load_series(conn, a)
    return a, s, build_context(a, s)


def one(conn, sql, *params):
    return conn.cursor().execute(sql, *params).fetchone()[0]


def key(d: date) -> int:
    return d.year * 10000 + d.month * 100 + d.day


# ----------------------------------------------------------------------------- which months are read (no database)


@pytest.mark.parametrize(
    ("first_forecast", "expected"),
    [
        (date(2026, 12, 31), date(2025, 10, 1)),  # as of Nov-26: FY27 is the current year, so FY26 starts in Oct 25
        (date(2026, 10, 31), date(2025, 10, 1)),  # as of Sep-26: the first forecast month already opens FY27
        (date(2027, 1, 31), date(2025, 10, 1)),
        (date(2026, 9, 30), date(2024, 10, 1)),  # as of Aug-26: FY26 is still open, the previous year is FY25
    ],
)
def test_the_previous_fiscal_year_starts_in_october_two_years_before_the_current_year_ends(first_forecast, expected):
    assert lead_start(first_forecast) == expected


# ----------------------------------------------------------------------------- the lead months (as of Nov-26)


def test_the_lead_months_complete_the_previous_fiscal_year_from_the_database(main_db):
    a, s, out = context_of(main_db)
    assert s.lead is not None and out.fyLead is not None
    first_forecast = a.forecast_months[0]
    start = lead_start(first_forecast)
    lead_months = s.lead.months
    # they end the month before the 12-month window and start at the first month of the previous fiscal year
    assert all(m >= start for m in lead_months) and all(m < a.hist_months[0] for m in lead_months)
    assert len(lead_months) == (a.hist_months[0].year - start.year) * 12 + a.hist_months[0].month - start.month
    assert [m.isoformat() for m in lead_months] == out.fyLead.months
    # as of the local Nov-26 database that is Oct 25 and Nov 25 (not typed anywhere: it follows from the as-of month)
    if a.as_of == date(2026, 11, 30):
        assert [m.isoformat() for m in lead_months] == ["2025-10-31", "2025-11-30"]
    for i, month in enumerate(lead_months):
        k = key(month)
        revenue = one(
            main_db,
            "SELECT SUM(f.Amount) FROM [demo].[Financials] f JOIN [demo].[Account] x ON x.AccountKey = f.AccountKey "
            "WHERE f.ScenarioKey = 1 AND f.DateKey = ? AND x.IsRevenue = 1",
            k,
        )
        assert out.fyLead.series.revenue[i] == pytest.approx(float(revenue))
        assert out.fyLead.series.arr[i] == pytest.approx(
            float(one(main_db, "SELECT SUM(ClosingARR) FROM [demo].[RecurringRevenue] WHERE ScenarioKey = 1 AND DateKey = ?", k))
        )
        assert out.fyLead.series.cash[i] == pytest.approx(
            float(one(main_db, "SELECT SUM(ClosingCash) FROM [demo].[CashFlow] WHERE ScenarioKey = 1 AND DateKey = ?", k))
        )
        assert out.fyLead.headcount[i] == pytest.approx(
            float(one(main_db, "SELECT SUM(Headcount) FROM [demo].[Headcount] WHERE ScenarioKey = 1 AND DateKey = ?", k))
        )
    # every account has a value for every lead month (a gap would make the previous year's total wrong)
    assert all(len(v) == len(lead_months) for v in out.fyLead.pl.values())


def test_there_are_no_lead_months_when_the_window_already_starts_with_the_fiscal_year(seed_db):
    a, s, out = context_of(seed_db)  # as of Sep-26 (the seed state)
    assert a.as_of.month == 9 and a.hist_months[0].month == 10
    assert s.lead is not None and s.lead.months == [] and out.fyLead is not None and out.fyLead.months == []


# ----------------------------------------------------------------------------- the FY outlook against SQL (Power BI's definition)


def _sql_total(conn, scenario_key: int, lo: int, hi: int, *, revenue: bool) -> float:
    cond = "x.AccountGroup = 'Revenue'" if revenue else "x.AccountGroup <> 'Revenue'"
    return float(
        one(
            conn,
            "SELECT COALESCE(SUM(f.Amount), 0) FROM [rpt].[Financials] f JOIN [rpt].[Account] x ON x.AccountKey = f.AccountKey "
            f"WHERE f.ScenarioKey = ? AND f.DateKey BETWEEN ? AND ? AND {cond}",
            scenario_key,
            lo,
            hi,
        )
    )


def test_fy_outlook_and_the_gaps_to_budget_equal_the_sql_that_power_bi_is_checked_against(main_db):
    a, s, out = context_of(main_db)
    published = out.lastPublished
    assert published is not None and published.aligned, "the check needs a last published version made at the current as-of month"
    fy_start = date(lead_start(a.forecast_months[0]).year + 1, 10, 1)
    fy_end = date(fy_start.year + 1, 9, 30)
    fy0, fye = key(fy_start), key(fy_end)
    as_of, next_key = key(a.as_of), key(a.forecast_months[0])
    version = s.last_published.scenario_key  # type: ignore[union-attr]

    # ---- what the page shows: the actual months of the year (window) and the version's months up to the year end
    actual_in_year = [i for i, m in enumerate(a.hist_months) if m >= fy_start]
    forecast_in_year = [i for i, m in enumerate(a.forecast_months) if m <= fy_end]
    revenue = sum(out.actual.series.revenue[i] for i in actual_in_year) + sum(published.series.revenue[i] for i in forecast_in_year)  # type: ignore[misc]
    ebitda = sum(out.actual.series.ebitda[i] for i in actual_in_year) + sum(published.series.ebitda[i] for i in forecast_in_year)  # type: ignore[misc]
    arr_end = published.series.arr[forecast_in_year[-1]]
    cash_end = published.series.cash[forecast_in_year[-1]]

    # ---- the SQL definition (powerbi/tests/verify_numbers.py): actual to the as-of month + the source's later months
    sql_rev = _sql_total(main_db, 1, fy0, as_of, revenue=True) + _sql_total(main_db, version, next_key, fye, revenue=True)
    sql_cost = _sql_total(main_db, 1, fy0, as_of, revenue=False) + _sql_total(main_db, version, next_key, fye, revenue=False)
    assert revenue == pytest.approx(sql_rev)
    assert ebitda == pytest.approx(sql_rev - sql_cost)
    actual_arr = float(one(main_db, "SELECT SUM(ClosingARR) FROM [rpt].[RecurringRevenue] WHERE ScenarioKey = 1 AND DateKey = ?", as_of))
    arr_move = float(
        one(
            main_db,
            "SELECT SUM(NewBusinessARR + ExpansionARR - ContractionARR - ChurnedARR) FROM [rpt].[RecurringRevenue] "
            "WHERE ScenarioKey = ? AND DateKey BETWEEN ? AND ?",
            version,
            next_key,
            fye,
        )
    )
    actual_cash = float(one(main_db, "SELECT ClosingCash FROM [rpt].[CashFlow] WHERE ScenarioKey = 1 AND DateKey = ?", as_of))
    cash_move = float(
        one(
            main_db,
            "SELECT SUM(FreeCashFlow) FROM [rpt].[CashFlow] WHERE ScenarioKey = ? AND DateKey BETWEEN ? AND ?",
            version,
            next_key,
            fye,
        )
    )
    assert arr_end == pytest.approx(actual_arr + arr_move, abs=0.01)
    assert cash_end == pytest.approx(actual_cash + cash_move, abs=0.01)

    # ---- the gaps to the full-year budget (what the ARR and cash gap bridges of Power BI end in)
    budget_rev = _sql_total(main_db, 2, fy0, fye, revenue=True)
    budget_cost = _sql_total(main_db, 2, fy0, fye, revenue=False)
    budget_arr = float(one(main_db, "SELECT SUM(ClosingARR) FROM [rpt].[RecurringRevenue] WHERE ScenarioKey = 2 AND DateKey = ?", fye))
    budget_cash = float(one(main_db, "SELECT ClosingCash FROM [rpt].[CashFlow] WHERE ScenarioKey = 2 AND DateKey = ?", fye))
    b = out.budget
    fye_pos = a.hist_months.index(fy_end) if fy_end in a.hist_months else 12 + a.forecast_months.index(fy_end)
    year_positions = [i for i, m in enumerate([*a.hist_months, *a.forecast_months]) if fy_start <= m <= fy_end]
    assert len(year_positions) == 12, "the Budget must cover the whole fiscal year inside the window"
    assert sum(b.series.revenue[i] for i in year_positions) == pytest.approx(budget_rev)  # type: ignore[misc]
    assert sum(b.series.ebitda[i] for i in year_positions) == pytest.approx(budget_rev - budget_cost)  # type: ignore[misc]
    assert b.series.arr[fye_pos] == pytest.approx(budget_arr)
    assert b.series.cash[fye_pos] == pytest.approx(budget_cash)
    assert revenue - sum(b.series.revenue[i] for i in year_positions) == pytest.approx(revenue - budget_rev)  # type: ignore[misc]
    # the cash gap recorded in ACCEPTANCE.md PBI-29, for the FC Dec-26 that exists today (made by the old sample engine)
    engine = one(main_db, "SELECT EngineVersion FROM [plan].[ForecastVersion] WHERE VersionId = ?", version - 1000)
    if published.name == "FC Dec-26" and engine == "sample-0.1":
        assert round(cash_end - budget_cash) == -2_689_028
