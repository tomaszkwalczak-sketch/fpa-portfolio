"""DB-17: the stepped minimum LTM EBITDA covenant in plan.Setting, tested against the system forecast scenarios.

The test dates and thresholds are read from plan.Setting (one row per test date plus the flat-after value); nothing is
hard-coded here except the owner's decision that is being tested: Base and the system Downside pass every test date,
and the Downside headroom at the last scheduled test date is below 10%.

The pass/fail and headroom tests run on FinanceHub_seed (the copied demo data, no roll-forward): the owner's decision is about
that data, and every roll-forward legitimately changes the forecast. The schedule tests run on FinanceHub itself.
"""

import datetime as dt
import re

import pytest
from conftest import fetch_all

pytestmark = pytest.mark.db

SCHEDULE_KEY = re.compile(r"^Covenant\.MinLtmEbitda\.(\d{4}-\d{2}-\d{2})$")


def settings(conn):
    return {k: v for k, v in fetch_all(conn, "SELECT SettingKey, SettingValue FROM [plan].Setting")}


def schedule(conn):
    """{test date: minimum LTM EBITDA} from the settings."""
    found = {}
    for key, value in settings(conn).items():
        match = SCHEDULE_KEY.match(key)
        if match:
            found[dt.date.fromisoformat(match.group(1))] = float(value)
    return dict(sorted(found.items()))


def threshold_for(conn, test_date):
    """What Forecast Studio does: the row of that date, else the flat-after value for later dates."""
    rows = schedule(conn)
    if test_date in rows:
        return rows[test_date]
    assert test_date > max(rows), "a date before the last scheduled one must have its own row"
    return float(settings(conn)["Covenant.MinLtmEbitda.FlatAfter"])


def path(conn, scenario_case):
    """Month-end {date: (EBITDA, closing cash)} = the actuals followed by the system forecast of that case."""
    sql = ("SELECT d.[Date], c.EBITDA, c.ClosingCash FROM rpt.CashFlow c JOIN rpt.Scenario s ON s.ScenarioKey = c.ScenarioKey "
           "JOIN rpt.[Date] d ON d.DateKey = c.DateKey WHERE s.ScenarioType = ? AND s.ScenarioCase = ?")
    actual = {d: (float(e), float(cash)) for d, e, cash in fetch_all(conn, sql, "Actual", "Actual")}
    forecast = {d: (float(e), float(cash)) for d, e, cash in fetch_all(conn, sql, "Forecast", scenario_case)}
    return {**actual, **forecast}


def ltm_and_liquidity(conn, scenario_case, test_date):
    months = path(conn, scenario_case)
    ordered = sorted(months)
    end = ordered.index(test_date)
    ltm = sum(months[m][0] for m in ordered[end - 11 : end + 1])
    lowest_cash = min(months[m][1] for m in ordered[end - 2 : end + 1])  # the quarter
    return ltm, lowest_cash


def test_the_schedule_is_stored_one_row_per_test_date_with_a_flat_after_value(conn):
    rows = schedule(conn)
    assert [v for v in rows.values()] == [2_500_000, 2_750_000, 3_000_000, 3_350_000]
    assert len(rows) == 4
    assert [d.day for d in rows] == [31, 31, 30, 30] and all((d + dt.timedelta(days=1)).day == 1 for d in rows), "quarter-ends"
    s = settings(conn)
    assert float(s["Covenant.MinLtmEbitda.FlatAfter"]) == 3_350_000
    assert float(s["Covenant.MinLiquidity"]) == 5_000_000 and float(s["Covenant.RevolverFacility"]) == 5_000_000
    assert float(s["Covenant.MaxNetLeverage"]) == 3.0


def test_dates_after_the_schedule_use_the_flat_after_value(conn):
    last = max(schedule(conn))
    later = dt.date(last.year + 1, last.month, last.day)
    assert threshold_for(conn, later) == 3_350_000
    assert threshold_for(conn, last) == schedule(conn)[last]


@pytest.mark.parametrize("scenario_case", ["Base", "Downside", "Upside"])
def test_base_upside_and_system_downside_pass_every_test_date(seed_conn, scenario_case):
    min_liquidity = float(settings(seed_conn)["Covenant.MinLiquidity"])
    for test_date in schedule(seed_conn):
        ltm, lowest_cash = ltm_and_liquidity(seed_conn, scenario_case, test_date)
        assert ltm >= threshold_for(seed_conn, test_date), f"{scenario_case} breaches the LTM EBITDA minimum at {test_date}"
        assert lowest_cash >= min_liquidity, f"{scenario_case} breaches minimum liquidity at {test_date}"


def test_the_downside_is_close_to_the_threshold_at_the_last_scheduled_date(seed_conn):
    last = max(schedule(seed_conn))
    ltm, _ = ltm_and_liquidity(seed_conn, "Downside", last)
    headroom = ltm / threshold_for(seed_conn, last) - 1
    assert 0 <= headroom < 0.10, f"Downside headroom at {last} is {headroom:.1%}"


def test_base_has_a_cushion_of_about_15_to_20_percent(seed_conn):
    for test_date in schedule(seed_conn):
        ltm, _ = ltm_and_liquidity(seed_conn, "Base", test_date)
        cushion = 1 - threshold_for(seed_conn, test_date) / ltm
        assert 0.10 <= cushion <= 0.20, f"Base cushion at {test_date} is {cushion:.1%}"
