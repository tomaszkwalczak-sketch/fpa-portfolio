"""DB-04: the as-of month is read from one place, demo.SyntheticDataNotice.ActualsThrough."""

import datetime as dt

import pytest
from conftest import fetch_all

pytestmark = pytest.mark.db


def as_of(conn):
    rows = fetch_all(conn, "SELECT ActualsThrough FROM demo.SyntheticDataNotice")
    assert len(rows) == 1, "exactly one notice row holds the as-of month"
    return rows[0][0]


def test_as_of_is_a_month_end(conn):
    value = as_of(conn)
    assert (value + dt.timedelta(days=1)).day == 1


def test_period_type_follows_as_of(conn):
    value = as_of(conn)
    wrong = fetch_all(
        conn,
        "SELECT COUNT(*) FROM demo.[Date] WHERE (PeriodType = 'Actual' AND [Date] > ?) "
        "OR (PeriodType = 'Forecast' AND [Date] <= ?) OR PeriodType NOT IN ('Actual', 'Forecast')",
        value, value,
    )[0][0]
    assert wrong == 0


def test_date_table_runs_from_oct_2024_to_at_least_as_of_plus_12_months(conn):
    value = as_of(conn)
    first, last = fetch_all(conn, "SELECT MIN([Date]), MAX([Date]) FROM demo.[Date]")[0]
    assert first == dt.date(2024, 10, 1)
    year, month = value.year + 1, value.month
    assert last >= dt.date(year, month, 1)


def test_actual_facts_end_exactly_at_as_of(conn):
    value = as_of(conn)
    key = value.year * 10000 + value.month * 100 + value.day
    last_actual = fetch_all(
        conn,
        "SELECT MAX(f.DateKey) FROM demo.Financials f JOIN demo.Scenario s ON s.ScenarioKey = f.ScenarioKey "
        "WHERE s.ScenarioType = 'Actual'",
    )[0][0]
    assert last_actual == key
