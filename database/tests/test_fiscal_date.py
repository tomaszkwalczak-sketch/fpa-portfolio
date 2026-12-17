"""V013 (milestone 2.2): fiscal-year attributes of rpt.Date. Fiscal year = October to September, named after the year it ends in."""

import datetime

import pytest
from conftest import fetch_all


def expected(d: datetime.date) -> tuple:
    """The rule, written independently of the SQL: (FiscalYear, sort, start, quarter, year-quarter, quarter sort, month number)."""
    fy = d.year + (1 if d.month >= 10 else 0)
    month_no = (d.month - 10) % 12 + 1
    q = (month_no - 1) // 3 + 1
    return (f"FY{fy % 100:02d}", fy, datetime.date(fy - 1, 10, 1), f"Q{q}", f"FY{fy % 100:02d} Q{q}", fy * 10 + q, month_no)


def test_rule_examples_without_a_database():
    assert expected(datetime.date(2026, 10, 1)) == ("FY27", 2027, datetime.date(2026, 10, 1), "Q1", "FY27 Q1", 20271, 1)
    assert expected(datetime.date(2027, 9, 30)) == ("FY27", 2027, datetime.date(2026, 10, 1), "Q4", "FY27 Q4", 20274, 12)
    assert expected(datetime.date(2025, 1, 15))[:2] == ("FY25", 2025) and expected(datetime.date(2025, 1, 15))[6] == 4
    assert expected(datetime.date(2024, 12, 31))[4] == "FY25 Q1"


@pytest.mark.db
def test_every_date_has_the_fiscal_attributes(conn):
    rows = fetch_all(conn, "SELECT [Date], FiscalYear, FiscalYearSort, FiscalYearStart, FiscalQuarter, FiscalYearQuarter, "
                           "FiscalYearQuarterSort, FiscalMonthNumber FROM rpt.[Date]")
    assert len(rows) > 1000
    for r in rows:
        assert tuple(r[1:]) == expected(r[0]), r[0]


@pytest.mark.db
def test_fiscal_quarters_hold_the_same_months_as_calendar_quarters(conn):
    """So the quarter-to-date measures do not change when the report moves to the fiscal year."""
    pairs = fetch_all(conn, "SELECT DISTINCT FiscalYearQuarter, YearQuarter FROM rpt.[Date]")
    assert len({p[0] for p in pairs}) == len(pairs), "each fiscal quarter must map to exactly one calendar quarter"
    assert len({p[1] for p in pairs}) == len(pairs), "and each calendar quarter to exactly one fiscal quarter"


@pytest.mark.db
def test_fiscal_year_runs_from_october_to_september(conn):
    rows = fetch_all(conn, "SELECT FiscalYear, MIN([Date]), MAX([Date]) FROM rpt.[Date] GROUP BY FiscalYear ORDER BY MIN([Date])")
    assert rows[0][0] == "FY25" and rows[0][1] == datetime.date(2024, 10, 1)
    for fy, first, last in rows[1:-1]:
        assert first.month == 10 and first.day == 1 and last.month == 9 and last.day == 30, fy


@pytest.mark.db
def test_the_legacy_calendar_columns_are_unchanged(conn):
    """The old columns keep their meaning: Year is the calendar year."""
    bad = fetch_all(conn, "SELECT COUNT(*) FROM rpt.[Date] r JOIN demo.[Date] d ON d.DateKey = r.DateKey "
                          "WHERE r.[Year] <> d.[Year] OR r.YearQuarter <> d.YearQuarter OR r.YearMonth <> d.YearMonth OR r.PeriodType <> d.PeriodType")
    assert bad[0][0] == 0
