"""DB-07 against the loaded database (the same rules as the file-based tests in test_seed_files.py)."""

import pytest
from conftest import fetch_all

pytestmark = pytest.mark.db


def count(conn, sql):
    return fetch_all(conn, sql)[0][0]


def test_capex_sums_to_cash_flow_capex(conn):
    sql = ("SELECT COUNT(*) FROM (SELECT DateKey, ScenarioKey, SUM(Amount) Amount FROM demo.Capex "
           "GROUP BY DateKey, ScenarioKey) c "
           "FULL JOIN demo.CashFlow f ON f.DateKey = c.DateKey AND f.ScenarioKey = c.ScenarioKey "
           "JOIN demo.Scenario s ON s.ScenarioKey = COALESCE(c.ScenarioKey, f.ScenarioKey) AND s.ScenarioType = 'Actual' "
           "WHERE c.Amount IS NULL OR f.CapitalExpenditure <> c.Amount")
    assert count(conn, sql) == 0


def test_working_capital_reproduces_change_in_working_capital(conn):
    sql = ("SELECT COUNT(*) FROM demo.WorkingCapital w JOIN demo.CashFlow c "
           "ON c.DateKey = w.DateKey AND c.ScenarioKey = w.ScenarioKey "
           "WHERE c.ChangeInWorkingCapital <> (w.DeferredRevenue - w.OpeningDeferredRevenue) "
           "- (w.AccountsReceivable - w.OpeningAccountsReceivable) + (w.AccountsPayable - w.OpeningAccountsPayable) "
           "+ w.OtherWorkingCapital")
    assert count(conn, sql) == 0
    assert count(conn, "SELECT COUNT(*) FROM demo.WorkingCapital WHERE OtherWorkingCapital <> 0") == 0
    assert count(conn, "SELECT COUNT(*) FROM demo.WorkingCapital") == count(
        conn, "SELECT COUNT(*) FROM demo.CashFlow c JOIN demo.Scenario s ON s.ScenarioKey = c.ScenarioKey "
              "WHERE s.ScenarioType = 'Actual'")


def test_pipeline_won_equals_actual_new_business_arr(conn):
    sql = ("SELECT COUNT(*) FROM demo.Pipeline p LEFT JOIN (SELECT r.DateKey, r.RegionKey, SUM(r.NewBusinessARR) New "
           "FROM demo.RecurringRevenue r JOIN demo.Scenario s ON s.ScenarioKey = r.ScenarioKey AND s.ScenarioType = 'Actual' "
           "GROUP BY r.DateKey, r.RegionKey) a ON a.DateKey = p.DateKey AND a.RegionKey = p.RegionKey "
           "WHERE a.New IS NULL OR a.New <> p.WonARR")
    assert count(conn, sql) == 0


def test_fx_rate_covers_every_month_end_in_date_for_usd_and_gbp(conn):
    sql = ("SELECT COUNT(*) FROM demo.[Date] d CROSS JOIN (VALUES ('USD'), ('GBP')) c(Currency) "
           "LEFT JOIN demo.FxRate x ON x.DateKey = d.DateKey AND x.Currency = c.Currency "
           "WHERE d.IsMonthEnd = 1 AND x.RateToEur IS NULL")
    assert count(conn, sql) == 0


def test_open_deals_close_after_as_of(conn):
    assert count(conn, "SELECT COUNT(*) FROM demo.PipelineDeal d CROSS JOIN demo.SyntheticDataNotice n "
                       "JOIN demo.[Date] x ON x.DateKey = d.ExpectedCloseDateKey WHERE x.[Date] <= n.ActualsThrough") == 0


def test_open_deals_are_well_formed_and_inside_the_forecast_window(conn):
    """What the engine needs from the open deals (engine/core.py): a weight between 0 and 1, a positive ARR, and an expected close month
    inside the 12-month window after the as-of month (a deal outside it is ignored by the pipeline method).

    This replaces the older check that the weighted pipeline (probability x ARR) is within 8% of the Base forecast's new business. That
    was true of the sample forecast the file was written for. Since milestone 5.0 Base is the engine's own case, and the engine's default
    method for new business is the run-rate (last 12 months x seasonality), not the pipeline, so the two differ by design (Dec-26: pipeline
    512k against Base 440k). The engine's pipeline rule itself (open deals until the sales cycle has passed, then created x win rate) is
    tested in apps/forecast-studio/tests/test_engine.py (FS-18)."""
    assert count(conn, "SELECT COUNT(*) FROM demo.PipelineDeal WHERE Probability <= 0 OR Probability > 1 OR ARR <= 0") == 0
    window = [r[0] for r in fetch_all(conn, "SELECT TOP 12 d.DateKey FROM demo.[Date] d CROSS JOIN demo.SyntheticDataNotice n "
                                            "WHERE d.IsMonthEnd = 1 AND d.[Date] > n.ActualsThrough ORDER BY d.DateKey")]
    assert len(window) == 12
    deals = [r[0] for r in fetch_all(conn, "SELECT DISTINCT ExpectedCloseDateKey FROM demo.PipelineDeal")]
    assert deals
    assert all(month in window for month in deals), sorted(set(deals) - set(window))
