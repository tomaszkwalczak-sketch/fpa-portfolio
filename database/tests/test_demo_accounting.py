"""DB-06: the legacy accounting checks (legacy/04_validate_demo_data.sql) as pytest.

Differences to the legacy script:
* the as-of month and the forecast window are read from demo.SyntheticDataNotice / demo.Date, not hard-coded;
* the legacy check on dbo.FinancialActuals is dropped: that table exists only in FinanceAnalytics.
Each test returns the number of failing rows or cells and must be 0.
"""

import pytest
from conftest import fetch_all

pytestmark = pytest.mark.db

SERIES = "PARTITION BY ScenarioKey, RegionKey, ProductKey, SegmentKey ORDER BY DateKey"


def count(conn, sql, *params):
    return fetch_all(conn, sql, *params)[0][0]


@pytest.fixture
def as_of_key(conn):
    row = fetch_all(conn, "SELECT YEAR(ActualsThrough) * 10000 + MONTH(ActualsThrough) * 100 + DAY(ActualsThrough) "
                          "FROM demo.SyntheticDataNotice")
    return row[0][0]


@pytest.fixture
def month_ends(conn):
    return [r[0] for r in fetch_all(conn, "SELECT DateKey FROM demo.[Date] WHERE IsMonthEnd = 1 ORDER BY DateKey")]


@pytest.fixture
def forecast_cases(conn):
    return [(r[0], r[1]) for r in fetch_all(
        conn, "SELECT ScenarioKey, Scenario FROM demo.Scenario WHERE ScenarioType = 'Forecast' ORDER BY ScenarioKey")]


# --- ARR and customers
def test_arr_bridge_closes_in_every_row(conn):
    assert count(conn, "SELECT COUNT(*) FROM demo.RecurringRevenue "
                       "WHERE ClosingARR <> OpeningARR + NewBusinessARR + ExpansionARR - ContractionARR - ChurnedARR") == 0


def test_arr_opening_equals_prior_closing(conn):
    assert count(conn, f"WITH s AS (SELECT OpeningARR, LAG(ClosingARR) OVER ({SERIES}) AS Prev FROM demo.RecurringRevenue) "
                       "SELECT COUNT(*) FROM s WHERE Prev IS NOT NULL AND OpeningARR <> Prev") == 0


def test_customers_opening_equals_prior_closing(conn):
    assert count(conn, f"WITH s AS (SELECT OpeningCustomers, LAG(ClosingCustomers) OVER ({SERIES}) AS Prev "
                       "FROM demo.RecurringRevenue) SELECT COUNT(*) FROM s WHERE Prev IS NOT NULL "
                       "AND OpeningCustomers <> Prev") == 0


def test_customer_bridge_closes(conn):
    assert count(conn, "SELECT COUNT(*) FROM demo.RecurringRevenue "
                       "WHERE ClosingCustomers <> OpeningCustomers + NewCustomers - ChurnedCustomers") == 0


def test_no_negative_arr_or_customers(conn):
    assert count(conn, "SELECT COUNT(*) FROM demo.RecurringRevenue WHERE ClosingARR < 0 OR ClosingCustomers < 0") == 0


def test_forecast_opening_arr_equals_last_actual_closing_arr(conn, as_of_key, month_ends, forecast_cases):
    first_forecast = min(m for m in month_ends if m > as_of_key)
    last_actual = fetch_all(conn, "SELECT SUM(ClosingARR) FROM demo.RecurringRevenue r JOIN demo.Scenario s "
                                  "ON s.ScenarioKey = r.ScenarioKey WHERE r.DateKey = ? AND s.ScenarioType = 'Actual'",
                            as_of_key)[0][0]
    for key, name in forecast_cases:
        opening = fetch_all(conn, "SELECT SUM(OpeningARR) FROM demo.RecurringRevenue WHERE DateKey = ? AND ScenarioKey = ?",
                            first_forecast, key)[0][0]
        assert opening == last_actual, name


def test_subscription_revenue_equals_average_arr_over_12_in_actual_and_budget(conn):
    """The seed scenarios (Actual, Budget): revenue is the average ARR over 12, with the tolerance these files were built with.

    The forecast cases are checked by the next test, because from milestone 5.0 their rows come from the engine, which adds a currency
    effect that this plain identity does not have."""
    sql = ("WITH rev AS (SELECT DateKey, ScenarioKey, SUM(Amount) Sub FROM demo.Financials WHERE AccountKey = 1 "
           "GROUP BY DateKey, ScenarioKey), arr AS (SELECT DateKey, ScenarioKey, "
           "SUM((OpeningARR + ClosingARR) / 2.0 / 12.0) Implied FROM demo.RecurringRevenue GROUP BY DateKey, ScenarioKey) "
           "SELECT COUNT(*) FROM rev JOIN arr ON arr.DateKey = rev.DateKey AND arr.ScenarioKey = rev.ScenarioKey "
           "JOIN demo.Scenario s ON s.ScenarioKey = rev.ScenarioKey AND s.ScenarioType IN ('Actual', 'Budget') "
           "WHERE ABS(rev.Sub - arr.Implied) > 18.0")
    assert count(conn, sql) == 0  # within EUR 0.50 per cell, 36 cells


# The forecast cases (Base, Upside, Downside) are written by job-official from the engine (milestone 5.0, app/case_sync.py). The engine's rule
# for subscription revenue (apps/forecast-studio/api/engine/core.py, docs/FORECAST_STUDIO.md section 4): per month, (opening + closing ARR) / 24
# per cell, and the North America part is billed in USD, so it is translated at the case's rate:
#     rate(m)   = ref + (end - ref) * m / 11          m = 0 for the month after the as-of month, 11 for the last month of the window
#     revenue   = other regions' (open + close) / 24  +  North America (open + close) / 24 * ((1 - usd) + usd * ref / rate(m))
# ref = the USD rate of the as-of month (demo.FxRate), usd = plan.Setting "Fx.NaUsdPct" / 100. Base and Upside leave the dollar where it is
# (end = ref, factor 1, so revenue = average ARR / 12); Downside sets end = 1.20 (engine/calculate.py, PRESETS), so revenue is lower than
# the ARR says by the currency effect: up to about EUR 107,000 a month in Nov-27. That gap is intended, not a rounding difference.
FORECAST_USD_END_RATE = {"Base": None, "Upside": None, "Downside": 1.20}  # None = no dollar move
FORECAST_TOLERANCE = 0.05  # EUR per cell: rounding only (the stored rows are rounded to the cent)


def test_forecast_subscription_revenue_follows_the_engine_rule(conn, as_of_key):
    ref = float(fetch_all(conn, "SELECT RateToEur FROM demo.FxRate WHERE DateKey = ? AND Currency = 'USD'", as_of_key)[0][0])
    usd = float(fetch_all(conn, "SELECT SettingValue FROM [plan].[Setting] WHERE SettingKey = 'Fx.NaUsdPct'")[0][0]) / 100
    for case, end in FORECAST_USD_END_RATE.items():
        end = ref if end is None else end
        key = fetch_all(conn, "SELECT ScenarioKey FROM demo.Scenario WHERE ScenarioType = 'Forecast' AND ScenarioCase = ?", case)[0][0]
        months = [r[0] for r in fetch_all(conn, "SELECT DISTINCT DateKey FROM demo.RecurringRevenue WHERE ScenarioKey = ? ORDER BY DateKey", key)]
        assert len(months) == 12, case  # the formula's m / 11 is the 12-month window
        for m, month in enumerate(months):
            factor = (1 - usd) + usd * ref / (ref + (end - ref) * m / 11)
            na, other = fetch_all(
                conn,
                "SELECT SUM(CASE WHEN g.Region = N'North America' THEN r.OpeningARR + r.ClosingARR ELSE 0 END), "
                "SUM(CASE WHEN g.Region <> N'North America' THEN r.OpeningARR + r.ClosingARR ELSE 0 END) "
                "FROM demo.RecurringRevenue r JOIN demo.Region g ON g.RegionKey = r.RegionKey "
                "WHERE r.ScenarioKey = ? AND r.DateKey = ?", key, month)[0]
            expected = (float(other) + float(na) * factor) / 24
            stored = float(fetch_all(conn, "SELECT SUM(Amount) FROM demo.Financials WHERE AccountKey = 1 AND ScenarioKey = ? AND DateKey = ?",
                                     key, month)[0][0])
            assert abs(stored - expected) <= FORECAST_TOLERANCE, (case, month, stored, expected)


# --- P&L against cash flow, and the cash roll-forward
def test_ebitda_equals_revenue_minus_cogs_minus_opex(conn):
    sql = ("WITH pl AS (SELECT f.DateKey, f.ScenarioKey, "
           "SUM(CASE WHEN a.IsRevenue = 1 THEN f.Amount ELSE 0 END) Revenue, "
           "SUM(CASE WHEN a.AccountGroup = N'Cost of Goods Sold' THEN f.Amount ELSE 0 END) Cogs, "
           "SUM(CASE WHEN a.AccountGroup IN (N'Sales & Marketing', N'Research & Development', "
           "N'General & Administrative') THEN f.Amount ELSE 0 END) Opex "
           "FROM demo.Financials f JOIN demo.Account a ON a.AccountKey = f.AccountKey GROUP BY f.DateKey, f.ScenarioKey) "
           "SELECT COUNT(*) FROM pl JOIN demo.CashFlow c ON c.DateKey = pl.DateKey AND c.ScenarioKey = pl.ScenarioKey "
           "JOIN demo.Scenario s ON s.ScenarioKey = pl.ScenarioKey "
           "WHERE ABS(c.EBITDA - (pl.Revenue - pl.Cogs - pl.Opex)) > CASE WHEN s.ScenarioType = 'Forecast' THEN 0.05 ELSE 0 END")
    # Actual and Budget are exact. The forecast cases come from the engine (milestone 5.0), which rounds the P&L rows and the cash flow
    # separately, so they may differ by a cent or two per month (seen: at most EUR 0.03): rounding only, EUR 0.05 at most.
    assert count(conn, sql) == 0


def test_operating_cash_flow_identity(conn):
    assert count(conn, "SELECT COUNT(*) FROM demo.CashFlow WHERE OperatingCashFlow <> "
                       "EBITDA + CashTaxes + InterestIncome + ChangeInWorkingCapital") == 0


def test_free_cash_flow_identity(conn):
    assert count(conn, "SELECT COUNT(*) FROM demo.CashFlow WHERE FreeCashFlow <> OperatingCashFlow - CapitalExpenditure") == 0


def test_closing_cash_identity(conn):
    assert count(conn, "SELECT COUNT(*) FROM demo.CashFlow WHERE ClosingCash <> OpeningCash + FreeCashFlow") == 0


def test_opening_cash_equals_prior_closing_cash(conn):
    assert count(conn, "WITH c AS (SELECT OpeningCash, LAG(ClosingCash) OVER (PARTITION BY ScenarioKey ORDER BY DateKey) "
                       "AS Prev FROM demo.CashFlow) SELECT COUNT(*) FROM c WHERE Prev IS NOT NULL AND OpeningCash <> Prev") == 0


# --- scenario coverage (from the as-of month, not from fixed months)
def covered_months(conn, scenario_type, scenario_key=None):
    sql = ("SELECT DISTINCT f.DateKey FROM demo.Financials f JOIN demo.Scenario s ON s.ScenarioKey = f.ScenarioKey "
           "WHERE s.ScenarioType = ?" + (" AND s.ScenarioKey = ?" if scenario_key else "") + " ORDER BY f.DateKey")
    params = (scenario_type, scenario_key) if scenario_key else (scenario_type,)
    return [r[0] for r in fetch_all(conn, sql, *params)]


def test_actuals_cover_every_month_end_up_to_as_of(conn, as_of_key, month_ends):
    assert covered_months(conn, "Actual") == [m for m in month_ends if m <= as_of_key]


def test_budget_covers_every_month_up_to_the_end_of_the_fiscal_year_of_the_as_of_month(conn, as_of_key, month_ends):
    """The fiscal year runs Oct-Sep. In the seed state the as-of month (Sep-26) closes FY26; after a roll into October the
    roll-forward job has created the Budget of the new year, so Budget then covers the whole of that fiscal year."""
    year, month = as_of_key // 10000, as_of_key // 100 % 100
    fiscal_year_end = (year + 1 if month >= 10 else year) * 10000 + 930
    assert covered_months(conn, "Budget") == [m for m in month_ends if m <= fiscal_year_end]


def test_each_forecast_case_covers_the_12_months_after_as_of(conn, as_of_key, month_ends, forecast_cases):
    expected = [m for m in month_ends if m > as_of_key][:12]
    assert len(expected) == 12
    for key, name in forecast_cases:
        assert covered_months(conn, "Forecast", key) == expected, name


def test_all_fact_dates_are_month_ends(conn):
    assert count(conn, "SELECT COUNT(*) FROM demo.Financials f JOIN demo.[Date] d ON d.DateKey = f.DateKey "
                       "WHERE d.IsMonthEnd = 0") == 0
