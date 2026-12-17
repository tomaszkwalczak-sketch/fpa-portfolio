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


def test_open_deals_close_after_as_of_and_weigh_close_to_base_forecast(conn):
    assert count(conn, "SELECT COUNT(*) FROM demo.PipelineDeal d CROSS JOIN demo.SyntheticDataNotice n "
                       "JOIN demo.[Date] x ON x.DateKey = d.ExpectedCloseDateKey WHERE x.[Date] <= n.ActualsThrough") == 0
    rows = fetch_all(conn, "SELECT d.ExpectedCloseDateKey, SUM(d.Probability * d.ARR) FROM demo.PipelineDeal d "
                           "GROUP BY d.ExpectedCloseDateKey")
    assert rows
    for month, weighted in rows:
        target = fetch_all(
            conn,
            "SELECT SUM(r.NewBusinessARR) FROM demo.RecurringRevenue r JOIN demo.Scenario s ON s.ScenarioKey = r.ScenarioKey "
            "WHERE s.ScenarioType = 'Forecast' AND s.ScenarioCase = 'Base' AND r.DateKey = ?", month)[0][0]
        assert abs(weighted / target - 1) <= 0.08, month
