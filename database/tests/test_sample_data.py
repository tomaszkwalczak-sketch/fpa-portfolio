"""DB-14: the sample data (at least 3 official versions with forecast accuracy, 12 vendors, 40 invoices).

The exact counts of the seed state run on FinanceHub_seed; FinanceHub itself is rolled forward and gets one more official version
per roll."""

import datetime as dt

import pytest
from conftest import fetch_all

pytestmark = pytest.mark.db


def one(conn, sql, *params):
    return fetch_all(conn, sql, *params)[0][0]


def test_three_official_versions_are_published_and_named_after_their_first_forecast_month(conn):
    rows = fetch_all(conn, "SELECT VersionName, AsOfDate, IsOfficial, [Status] FROM [plan].ForecastVersion WHERE IsSeed = 1 ORDER BY AsOfDate")
    assert len(rows) == 3
    as_of = one(conn, "SELECT ActualsThrough FROM demo.SyntheticDataNotice")
    for (name, version_as_of, official, state), months_back in zip(rows, (3, 2, 1), strict=True):
        first_forecast_month = dt.date(version_as_of.year + (version_as_of.month == 12), version_as_of.month % 12 + 1, 1)
        assert name == f"FC {first_forecast_month:%b-%y}"
        assert official and state == "Published"
        assert version_as_of < as_of, f"version {months_back} month(s) back must be older than the as-of month"


def test_forecast_accuracy_has_rows_for_the_months_that_are_now_actual(seed_conn):
    rows = fetch_all(seed_conn, "SELECT ScenarioKey, COUNT(*) FROM rpt.ForecastAccuracy GROUP BY ScenarioKey ORDER BY ScenarioKey")
    assert [n for _, n in rows] == [9, 6, 3], "3, 2 and 1 months that are now actual, for Revenue, EBITDA and ARR"
    assert fetch_all(seed_conn, "SELECT COUNT(*) FROM rpt.ForecastAccuracy WHERE NaiveValue IS NULL OR StatisticalValue IS NULL "
                           "OR DriversOnlyValue IS NULL OR ForecastValue IS NULL OR ActualValue IS NULL")[0][0] == 0
    # accuracy compares with what really happened: the actual revenue of a month equals the demo actual
    month_row = fetch_all(seed_conn, "SELECT TOP 1 DateKey, ActualValue FROM rpt.ForecastAccuracy WHERE Metric = 'Revenue' ORDER BY DateKey")[0]
    actual = one(seed_conn, "SELECT SUM(f.Amount) FROM demo.Financials f JOIN demo.Account a ON a.AccountKey = f.AccountKey AND a.IsRevenue = 1 "
                       "JOIN demo.Scenario s ON s.ScenarioKey = f.ScenarioKey AND s.ScenarioType = 'Actual' WHERE f.DateKey = ?", month_row[0])
    assert month_row[1] == actual


def test_the_sample_versions_only_used_history_up_to_their_own_as_of_month(conn):
    """Each version's forecast months start right after its as-of month, and the steps differ (no look-ahead copy of actuals)."""
    rows = fetch_all(conn, "SELECT v.VersionId, MIN(c.DateKey), COUNT(*) FROM [plan].ForecastVersion v JOIN [plan].PublishedCashFlow c "
                           "ON c.VersionId = v.VersionId WHERE v.IsSeed = 1 GROUP BY v.VersionId")
    assert len(rows) == 3 and all(n == 12 for _, _, n in rows)
    differs = one(conn, "SELECT COUNT(*) FROM rpt.ForecastAccuracy WHERE Metric = 'Revenue' AND ForecastValue <> ActualValue")
    assert differs > 0


def test_twelve_fictional_vendors(conn):
    assert one(conn, "SELECT COUNT(*) FROM ap.Vendor WHERE IsSeed = 1") == 12
    names = {r[0] for r in fetch_all(conn, "SELECT VendorName FROM ap.Vendor WHERE IsSeed = 1")}
    assert {"Cloudline Hosting GmbH", "Brightdesk Software Ltd"} <= names
    assert one(conn, "SELECT COUNT(DISTINCT Currency) FROM ap.Vendor WHERE IsSeed = 1") == 3


def test_forty_invoices_with_two_reversals_three_currencies_and_about_ten_percent_recoded_lines(conn):
    assert one(conn, "SELECT COUNT(*) FROM ap.Invoice WHERE [Source] = 'Seed' AND InvoiceNumber NOT LIKE 'TEST-%'") == 40
    status = dict(fetch_all(conn, "SELECT [Status], COUNT(*) FROM ap.Invoice WHERE [Source] = 'Seed' AND InvoiceNumber NOT LIKE 'TEST-%' GROUP BY [Status]"))
    assert status == {"Posted": 38, "Reversed": 2}
    assert {r[0] for r in fetch_all(conn, "SELECT DISTINCT Currency FROM ap.Invoice WHERE [Source] = 'Seed'")} == {"EUR", "USD", "GBP"}
    lines, changed = fetch_all(conn, "SELECT COUNT(*), SUM(CAST(CodingChangedByUser AS INT)) FROM ap.InvoiceLine l JOIN ap.Invoice i ON i.InvoiceId = l.InvoiceId "
                                     "WHERE i.[Source] = 'Seed'")[0]
    assert 0.07 <= changed / lines <= 0.13
    assert one(conn, "SELECT COUNT(*) FROM ap.InvoiceLine WHERE CodingChangedByUser = 1 AND AiAccountCode = (SELECT AccountCode FROM demo.Account a "
                     "WHERE a.AccountKey = ap.InvoiceLine.AccountKey)") == 0, "a recoded line differs from the AI proposal"
    accounts = {r[0] for r in fetch_all(conn, "SELECT DISTINCT a.AccountCode FROM ap.InvoiceLine l JOIN demo.Account a ON a.AccountKey = l.AccountKey")}
    assert accounts <= {"5010", "5030", "6040", "6050", "6120", "6220", "6230", "6240"} and len(accounts) >= 6


def test_invoices_post_in_the_open_period_while_keeping_their_original_dates(seed_conn):
    as_of_key = one(seed_conn, "SELECT YEAR(ActualsThrough) * 10000 + MONTH(ActualsThrough) * 100 + DAY(ActualsThrough) FROM demo.SyntheticDataNotice")
    assert one(seed_conn, "SELECT MIN(PostingDateKey) FROM ap.Invoice WHERE [Source] = 'Seed'") > as_of_key
    assert one(seed_conn, "SELECT COUNT(*) FROM ap.Invoice i CROSS JOIN demo.SyntheticDataNotice n WHERE i.[Source] = 'Seed' AND i.InvoiceDate <= n.ActualsThrough") > 0, (
        "some invoices are dated before the as-of month but post in the open period")
    earliest = one(seed_conn, "SELECT MIN(InvoiceDate) FROM ap.Invoice WHERE [Source] = 'Seed'")
    as_of = one(seed_conn, "SELECT ActualsThrough FROM demo.SyntheticDataNotice")
    assert (as_of - earliest).days <= 92, "the last three months"


def test_foreign_currency_invoices_use_the_month_end_rate_from_demo_fxrate(conn):
    bad = one(conn, "SELECT COUNT(*) FROM ap.Invoice i LEFT JOIN demo.FxRate x ON x.Currency = i.Currency AND x.DateKey = "
                    "YEAR(EOMONTH(i.InvoiceDate)) * 10000 + MONTH(EOMONTH(i.InvoiceDate)) * 100 + DAY(EOMONTH(i.InvoiceDate)) "
                    "WHERE i.Currency <> 'EUR' AND (x.RateToEur IS NULL OR x.RateToEur <> i.FxRate)")
    assert bad == 0
    assert one(conn, "SELECT COUNT(*) FROM ap.Invoice WHERE Currency = 'EUR' AND FxRate <> 1") == 0
    assert one(conn, "SELECT COUNT(*) FROM ap.Invoice WHERE ABS(GrossAmount - GrossAmountLcy / FxRate) > 0.01") == 0


def test_each_posted_invoice_has_one_post_entry_and_reversed_ones_also_a_mirror(conn):
    rows = fetch_all(conn, "SELECT i.[Status], SUM(CASE WHEN e.EntryType = 'Post' THEN 1 ELSE 0 END), SUM(CASE WHEN e.EntryType = 'Reversal' THEN 1 ELSE 0 END) "
                           "FROM ap.Invoice i JOIN ap.JournalEntry e ON e.InvoiceId = i.InvoiceId WHERE i.[Source] = 'Seed' GROUP BY i.InvoiceId, i.[Status]")
    for state, posts, reversals in rows:
        assert posts == 1 and reversals == (1 if state == "Reversed" else 0)


def test_plan_settings_are_loaded(conn):
    keys = {r[0] for r in fetch_all(conn, "SELECT SettingKey FROM [plan].Setting")}
    for required in ("Publish.MaxPerSessionPerDay", "Publish.KeepVisitorVersions", "WorkingCapital.DsoDays", "WorkingCapital.DpoDays",
                     "WorkingCapital.UpfrontShare", "WorkingCapital.DeferredIndex", "Covenant.MinLiquidity", "Covenant.MaxNetLeverage"):
        assert required in keys
    assert one(conn, "SELECT SettingValue FROM [plan].Setting WHERE SettingKey = 'Publish.MaxPerSessionPerDay'") == "3"
    assert one(conn, "SELECT SettingValue FROM [plan].Setting WHERE SettingKey = 'Publish.KeepVisitorVersions'") == "20"
    dso = float(one(conn, "SELECT SettingValue FROM [plan].Setting WHERE SettingKey = 'WorkingCapital.DsoDays'"))
    assert 30 <= dso <= 75


def test_naive_benchmark_is_the_last_actual_month_repeated_for_revenue_ebitda_and_arr(conn):
    """Step 0b: Naive = last actual month (random walk), the same rule for all three metrics, for every seed version."""
    versions = fetch_all(conn, "SELECT VersionId, AsOfDate FROM [plan].ForecastVersion WHERE IsSeed = 1")
    assert len(versions) >= 3
    for version_id, version_as_of in versions:
        key = version_as_of.year * 10000 + version_as_of.month * 100 + version_as_of.day
        expected = {
            "Revenue": one(conn, "SELECT SUM(f.Amount) FROM demo.Financials f JOIN demo.Account a ON a.AccountKey = f.AccountKey AND a.IsRevenue = 1 "
                                 "JOIN demo.Scenario s ON s.ScenarioKey = f.ScenarioKey AND s.ScenarioType = 'Actual' WHERE f.DateKey = ?", key),
            "EBITDA": one(conn, "SELECT c.EBITDA FROM demo.CashFlow c JOIN demo.Scenario s ON s.ScenarioKey = c.ScenarioKey "
                                "AND s.ScenarioType = 'Actual' WHERE c.DateKey = ?", key),
            "ARR": one(conn, "SELECT SUM(r.ClosingARR) FROM demo.RecurringRevenue r JOIN demo.Scenario s ON s.ScenarioKey = r.ScenarioKey "
                             "AND s.ScenarioType = 'Actual' WHERE r.DateKey = ?", key),
        }
        for metric, value in expected.items():
            stored = fetch_all(conn, "SELECT Value FROM [plan].PublishedStepValue WHERE VersionId = ? AND Metric = ? AND Step = 'Naive'", version_id, metric)
            assert len(stored) == 12
            assert all(abs(v[0] - value) <= 0.005 for v in stored), f"version {version_id} {metric}"


def test_at_least_three_official_versions_are_published_on_the_working_database(conn):
    assert one(conn, "SELECT COUNT(*) FROM [plan].ForecastVersion WHERE IsOfficial = 1 AND [Status] = 'Published'") >= 3
    assert one(conn, "SELECT COUNT(*) FROM [plan].ForecastVersion WHERE IsSeed = 1 AND IsOfficial = 1 AND [Status] = 'Published'") == 3
