"""DB-08, DB-09 and the accounting checks of docs/DATA_CONTRACT.md section 5 (the permissions matrix is test_permissions.py).

These run against the rpt views, so they also cover every published version.
"""

import helpers
import pytest
from conftest import fetch_all

pytestmark = pytest.mark.db

# docs/DATA_CONTRACT.md section 3.1: view -> exact column list (in order)
CONTRACT_VIEWS = {
    "Date": "DateKey Date Year Quarter YearQuarter YearQuarterSort MonthNumber MonthName MonthShort YearMonth YearMonthSort DayOfMonth IsMonthEnd PeriodType "
            "FiscalYear FiscalYearSort FiscalYearStart FiscalQuarter FiscalYearQuarter FiscalYearQuarterSort FiscalMonthNumber",
    "Scenario": "ScenarioKey Scenario ScenarioType ScenarioCase SortOrder VersionName ForecastCase AsOfDate PublishedAtUtc PublishedBy IsOfficial VersionComment",
    "Department": "DepartmentKey Department CostFunction SortOrder",
    "Account": "AccountKey AccountCode Account AccountGroup AccountGroupSort CostType DepartmentKey IsRevenue",
    "Region": "RegionKey Region SortOrder",
    "Product": "ProductKey Product ProductFamily SortOrder",
    "CustomerSegment": "SegmentKey CustomerSegment SortOrder",
    "ProfitAndLossLine": "LineKey LineCode ProfitAndLossLine LineType SortOrder IndentLevel IsSubtotal",
    "Financials": "DateKey ScenarioKey AccountKey DepartmentKey RegionKey ProductKey SegmentKey Amount",
    "RecurringRevenue": "DateKey ScenarioKey RegionKey ProductKey SegmentKey OpeningARR NewBusinessARR ExpansionARR ContractionARR ChurnedARR ClosingARR "
                        "OpeningCustomers NewCustomers ChurnedCustomers ClosingCustomers",
    "Headcount": "DateKey ScenarioKey DepartmentKey Headcount",
    "CashFlow": "DateKey ScenarioKey OpeningCash EBITDA CashTaxes InterestIncome ChangeInWorkingCapital OperatingCashFlow CapitalExpenditure FreeCashFlow ClosingCash",
    "ForecastAccuracy": "ScenarioKey DateKey Metric NaiveValue StatisticalValue DriversOnlyValue ForecastValue ActualValue",
    "ApVendor": "VendorKey VendorName Country Currency DefaultAccountKey IsSeed VendorNameShown",
    "ApInvoice": "InvoiceKey InvoiceNumber VendorKey InvoiceDate PostingDateKey DueDate Currency NetAmountLcy TaxAmountLcy GrossAmountLcy FxRate GrossAmount "
                 "Status Source ExtractionConfidence ProcessingSeconds AiCostUsd CreatedAtUtc PostedAtUtc VendorNameShown InvoiceNumberShown DocType PaidBy VatTreatment",
    "ApInvoiceLine": "InvoiceKey LineNumber Description Quantity UnitPriceLcy NetAmount TaxRate AccountKey DepartmentKey RegionKey CodingConfidence CodingReason CodingChangedByUser DescriptionShown CodingReasonShown",
    "ApJournalLine": "JournalEntryKey InvoiceKey PostingDateKey EntryType LineNumber LedgerAccountCode LedgerAccountName AccountKey DepartmentKey RegionKey Debit Credit PostedAtUtc",
    "LedgerAccount": "LedgerAccountCode LedgerAccountName AccountClass AccountKey",
    "OpenInvoices": None,  # view 19 is read by the Platform API; the contract lists no columns
}
# views 1-12 keep the exact column names AND types of the demo tables
DEMO_TWIN = ["Date", "Scenario", "Department", "Account", "Region", "Product", "CustomerSegment", "ProfitAndLossLine", "Financials",
             "RecurringRevenue", "Headcount", "CashFlow"]


def columns(conn, schema, name):
    rows = fetch_all(
        conn,
        "SELECT COLUMN_NAME, DATA_TYPE, CHARACTER_MAXIMUM_LENGTH, NUMERIC_PRECISION, NUMERIC_SCALE FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = ? AND TABLE_NAME = ? ORDER BY ORDINAL_POSITION",
        schema, name,
    )
    return [tuple(r) for r in rows]


# ---------------------------------------------------------------- 1. every view exists with exactly the listed columns and types
@pytest.mark.parametrize("view", list(CONTRACT_VIEWS))
def test_view_exists_with_exactly_the_contract_columns(conn, view):
    actual = [c[0] for c in columns(conn, "rpt", view)]
    assert actual, f"rpt.{view} does not exist"
    expected = CONTRACT_VIEWS[view]
    if expected is not None:
        assert actual == expected.split()


@pytest.mark.parametrize("view", DEMO_TWIN)
def test_views_1_to_12_keep_the_types_of_the_demo_tables(conn, view):
    twin = {c[0]: c for c in columns(conn, "demo", view)}
    for column in columns(conn, "rpt", view):
        if column[0] in twin:
            assert column == twin[column[0]], f"rpt.{view}.{column[0]} differs from demo.{view}"


def test_the_contract_lists_19_views_and_all_exist(conn):
    names = {r[0] for r in fetch_all(conn, "SELECT name FROM sys.views WHERE schema_id = SCHEMA_ID('rpt')")}
    assert names == set(CONTRACT_VIEWS) and len(names) == 19


# ---------------------------------------------------------------- 2. views return rows; 9-12 for every scenario
@pytest.mark.parametrize("view", list(CONTRACT_VIEWS))
def test_every_view_returns_rows(conn, view):
    assert fetch_all(conn, f"SELECT COUNT(*) FROM rpt.[{view}]")[0][0] > 0


@pytest.mark.parametrize("view", ["Financials", "RecurringRevenue", "Headcount", "CashFlow"])
def test_fact_views_have_rows_for_every_scenario_in_rpt_scenario(conn, view):
    missing = fetch_all(conn, f"SELECT s.ScenarioKey, s.Scenario FROM rpt.Scenario s WHERE NOT EXISTS (SELECT 1 FROM rpt.[{view}] f WHERE f.ScenarioKey = s.ScenarioKey)")
    assert missing == []


# ---------------------------------------------------------------- 3. DB-09: versions never look like the system forecast
def test_versions_are_never_forecast_base_upside_or_downside_and_keys_are_1000_plus(conn):
    versions = fetch_all(conn, "SELECT ScenarioKey, ScenarioType, ScenarioCase FROM rpt.Scenario WHERE VersionName IS NOT NULL")
    assert len(versions) >= 3
    for key, scenario_type, scenario_case in versions:
        assert key >= 1000
        assert scenario_type == "Version" and scenario_case == "Version"
    bad = fetch_all(conn, "SELECT COUNT(*) FROM rpt.Scenario WHERE ScenarioKey >= 1000 AND (ScenarioType IN ('Forecast','Base','Upside','Downside') "
                          "OR ScenarioCase IN ('Forecast','Base','Upside','Downside'))")[0][0]
    assert bad == 0
    demo = fetch_all(conn, "SELECT ScenarioKey, VersionName, IsOfficial FROM rpt.Scenario WHERE ScenarioKey < 1000 ORDER BY ScenarioKey")
    assert [r[0] for r in demo] == [1, 2, 3, 4, 5] and all(r[1] is None and r[2] is None for r in demo)


def test_the_system_forecast_still_selects_exactly_three_scenarios(conn):
    """The existing Power BI measures read ScenarioType = Forecast and ScenarioCase = Base; versions must not match."""
    assert fetch_all(conn, "SELECT COUNT(*) FROM rpt.Scenario WHERE ScenarioType = 'Forecast'")[0][0] == 3
    assert fetch_all(conn, "SELECT COUNT(*) FROM rpt.Scenario WHERE ScenarioType = 'Forecast' AND ScenarioCase = 'Base'")[0][0] == 1


def test_archived_and_draft_versions_are_not_in_rpt(scratch):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST hidden")
    assert fetch_all(scratch, "SELECT COUNT(*) FROM rpt.Scenario WHERE ScenarioKey = ?", 1000 + version)[0][0] == 0


# ---------------------------------------------------------------- 4. accounting checks over the whole read model
def test_arr_and_customer_bridges_close_for_every_row_including_versions(conn):
    bad = fetch_all(conn, "SELECT COUNT(*) FROM rpt.RecurringRevenue WHERE ClosingARR <> OpeningARR + NewBusinessARR + ExpansionARR - ContractionARR - ChurnedARR "
                          "OR ClosingCustomers <> OpeningCustomers + NewCustomers - ChurnedCustomers")[0][0]
    assert bad == 0


def test_cash_rolls_forward_for_every_scenario_including_versions(conn):
    identities = fetch_all(conn, "SELECT COUNT(*) FROM rpt.CashFlow WHERE OperatingCashFlow <> EBITDA + CashTaxes + InterestIncome + ChangeInWorkingCapital "
                                 "OR FreeCashFlow <> OperatingCashFlow - CapitalExpenditure OR ClosingCash <> OpeningCash + FreeCashFlow")[0][0]
    assert identities == 0
    gaps = fetch_all(conn, "WITH c AS (SELECT ScenarioKey, OpeningCash, LAG(ClosingCash) OVER (PARTITION BY ScenarioKey ORDER BY DateKey) AS Prev FROM rpt.CashFlow) "
                           "SELECT COUNT(*) FROM c WHERE Prev IS NOT NULL AND OpeningCash <> Prev")[0][0]
    assert gaps == 0


def test_every_journal_entry_balances_to_the_cent(conn):
    unbalanced = fetch_all(conn, "SELECT COUNT(*) FROM (SELECT JournalEntryKey FROM rpt.ApJournalLine GROUP BY JournalEntryKey HAVING SUM(Debit) <> SUM(Credit)) x")[0][0]
    assert unbalanced == 0
    assert fetch_all(conn, "SELECT COUNT(*) FROM rpt.ApJournalLine")[0][0] > 100


def test_published_versions_cover_exactly_12_months_each(conn):
    rows = fetch_all(conn, "SELECT ScenarioKey, COUNT(DISTINCT DateKey) FROM rpt.CashFlow WHERE ScenarioKey >= 1000 GROUP BY ScenarioKey")
    assert rows and all(n == 12 for _, n in rows)


def test_draft_invoices_are_not_in_the_read_model(scratch):
    session = helpers.new_session(scratch)
    invoice = helpers.draft_invoice(scratch, session)
    assert fetch_all(scratch, "SELECT COUNT(*) FROM rpt.ApInvoice WHERE InvoiceKey = ?", invoice)[0][0] == 0
    assert fetch_all(scratch, "SELECT COUNT(*) FROM rpt.ApInvoiceLine WHERE InvoiceKey = ?", invoice)[0][0] == 0
    assert fetch_all(scratch, "SELECT COUNT(*) FROM rpt.OpenInvoices WHERE InvoiceKey = ?", invoice)[0][0] == 0
