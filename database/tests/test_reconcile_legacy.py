"""DB-03 (local part): the demo data equals the seed files AND the original FinanceAnalytics.demo, exactly.

* FULL exact comparison: on FinanceHub_seed, the seed-state database (migrations + seed files + samples, no roll-forward, built by
  tools/build_seed_db.py). Every table, every row, every column. Power BI milestone 2.1 compares the legacy report with the same database.
* LIMITED comparison: on FinanceHub, which the monthly job rolls forward. There the history up to the seed as-of month (Actual and
  Budget facts, derived history, dimensions, the Date table except PeriodType, FX rates) must still equal the seed files, and the
  appended months are checked by the roll-forward tests.
FinanceAnalytics is only ever read (SELECT). Rows are compared as exact text, in primary-key order.
"""

import pytest
import seedlib
from conftest import fetch_all

pytestmark = pytest.mark.db

FACT_TABLES = ("Financials", "RecurringRevenue", "Headcount", "CashFlow")
HISTORY_DERIVED = ("Capex", "WorkingCapital", "Pipeline")
ACTUAL_AND_BUDGET = (1, 2)  # the scenario keys of Actual and Budget in the seed


def table_rows(connection, table, columns, order, where="", *params):
    select_list = ", ".join(f"[{c}]" for c in columns)
    order_by = ", ".join(f"[{c}]" for c in order)
    return [[seedlib.to_text(v) for v in row]
            for row in fetch_all(connection, f"SELECT {select_list} FROM [demo].[{table}] {where} ORDER BY {order_by}", *params)]


def column_types(connection, table):
    rows = fetch_all(
        connection,
        "SELECT COLUMN_NAME, DATA_TYPE, NUMERIC_PRECISION, NUMERIC_SCALE FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = 'demo' AND TABLE_NAME = ? ORDER BY ORDINAL_POSITION",
        table,
    )
    return [(name, seedlib.sql_type_name(dtype, prec, scale)) for name, dtype, prec, scale in rows]


def seed_as_of_key():
    return int(seedlib.read_dicts(seedlib.LEGACY_DIR, "SyntheticDataNotice")[0]["ActualsThrough"].replace("-", ""))


# ------------------------------------------------------------------------------ full: FinanceHub_seed
@pytest.mark.parametrize("directory,table", seedlib.LOAD_ORDER, ids=[t for _, t in seedlib.LOAD_ORDER])
def test_seed_database_equals_seed_files(seed_conn, directory, table):
    header, expected = seedlib.read_table(directory, table)
    entry = seedlib.read_manifest(directory)["tables"][table]
    assert column_types(seed_conn, table) == [tuple(c) for c in entry["columns"]], "column names or types differ"
    pk = {**seedlib.LEGACY_TABLES, **seedlib.DERIVED_TABLES}[table]
    assert table_rows(seed_conn, table, header, pk) == expected


@pytest.mark.parametrize("table", list(seedlib.LEGACY_TABLES))
def test_seed_database_equals_financeanalytics(seed_conn, legacy_conn, table):
    assert column_types(seed_conn, table) == column_types(legacy_conn, table)
    columns = [name for name, _ in column_types(legacy_conn, table)]
    pk = seedlib.LEGACY_TABLES[table]
    new, old = table_rows(seed_conn, table, columns, pk), table_rows(legacy_conn, table, columns, pk)
    assert len(new) == len(old), f"row count differs: {len(new)} vs {len(old)}"
    assert new == old


# ------------------------------------------------------------------------------ limited: FinanceHub (rolled forward)
@pytest.mark.parametrize("table", [t for t in seedlib.LEGACY_TABLES if t not in FACT_TABLES + ("Date", "SyntheticDataNotice")])
def test_working_database_keeps_the_seed_dimensions(conn, table):
    header, expected = seedlib.read_table(seedlib.LEGACY_DIR, table)
    assert table_rows(conn, table, header, seedlib.LEGACY_TABLES[table]) == expected


def test_working_database_keeps_the_seed_calendar_apart_from_period_type(conn):
    header, expected = seedlib.read_table(seedlib.LEGACY_DIR, "Date")
    columns = [c for c in header if c != "PeriodType"]
    keep = [header.index(c) for c in columns]
    seed_rows = [[row[i] for i in keep] for row in expected]
    last_key = int(expected[-1][header.index("DateKey")])
    assert table_rows(conn, "Date", columns, ["DateKey"], "WHERE DateKey <= ?", last_key) == seed_rows


@pytest.mark.parametrize("table", FACT_TABLES)
def test_working_database_keeps_actual_and_budget_history_up_to_the_seed_as_of(conn, table):
    header, expected = seedlib.read_table(seedlib.LEGACY_DIR, table)
    as_of = seed_as_of_key()
    history = [row for row in expected
              if int(row[header.index("DateKey")]) <= as_of and int(row[header.index("ScenarioKey")]) in ACTUAL_AND_BUDGET]
    assert history, table
    found = table_rows(conn, table, header, seedlib.LEGACY_TABLES[table],
                       "WHERE DateKey <= ? AND ScenarioKey IN (1, 2)", as_of)
    assert found == history


@pytest.mark.parametrize("table", HISTORY_DERIVED)
def test_working_database_keeps_the_derived_history_up_to_the_seed_as_of(conn, table):
    header, expected = seedlib.read_table(seedlib.DERIVED_DIR, table)
    as_of = seed_as_of_key()
    history = [row for row in expected if int(row[header.index("DateKey")]) <= as_of]
    assert table_rows(conn, table, header, seedlib.DERIVED_TABLES[table], "WHERE DateKey <= ?", as_of) == history


def test_working_database_keeps_the_seed_fx_rates(conn):
    header, expected = seedlib.read_table(seedlib.DERIVED_DIR, "FxRate")
    last_key = max(int(row[header.index("DateKey")]) for row in expected)
    assert table_rows(conn, "FxRate", header, seedlib.DERIVED_TABLES["FxRate"], "WHERE DateKey <= ?", last_key) == expected
