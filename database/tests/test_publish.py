"""DB-10 and DB-11: plan.usp_PublishVersion and plan.usp_ArchiveVersion (success and failure paths, limits, cap)."""

import copy
from collections import defaultdict
from decimal import Decimal

import helpers
import pytest
from conftest import fetch_all

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip these modules
pytestmark = pytest.mark.db

PUBLISHED_TABLES = ("PublishedFinancials", "PublishedRecurringRevenue", "PublishedHeadcount", "PublishedCashFlow", "PublishedStepValue")


def counts(conn, version_id):
    return {t: fetch_all(conn, f"SELECT COUNT(*) FROM [plan].{t} WHERE VersionId = ?", version_id)[0][0] for t in PUBLISHED_TABLES}


def status(conn, version_id):
    return fetch_all(conn, "SELECT [Status] FROM [plan].ForecastVersion WHERE VersionId = ?", version_id)[0][0]


# ---------------------------------------------------------------- DB-10: success
def test_publish_writes_all_tables_and_totals_match_the_payload(scratch):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST publish")
    payload = helpers.payload_for(scratch, version)
    revenue, ebitda, closing_arr, closing_cash = helpers.publish(scratch, version, session, payload)

    totals = payload["totals"]
    assert abs(revenue - Decimal(str(totals["revenue"]))) <= 1
    assert abs(ebitda - Decimal(str(totals["ebitda"]))) <= 1
    assert abs(closing_arr - Decimal(str(totals["closingArr"]))) <= 1
    assert abs(closing_cash - Decimal(str(totals["closingCash"]))) <= 1
    assert status(scratch, version) == "Published"
    written = counts(scratch, version)
    assert all(n > 0 for n in written.values()), written
    assert written["PublishedCashFlow"] == 12 and written["PublishedHeadcount"] == 6 * 12
    # the version is a Version scenario in rpt, never Forecast/Base
    row = fetch_all(scratch, "SELECT ScenarioType, ScenarioCase, ScenarioKey FROM rpt.Scenario WHERE ScenarioKey = ?", 1000 + version)[0]
    assert tuple(row) == ("Version", "Version", 1000 + version)


def test_allocation_is_exact_to_the_cent_per_account_and_month(scratch):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST allocation")
    payload = helpers.payload_for(scratch, version)
    helpers.publish(scratch, version, session, payload)

    expected = defaultdict(Decimal)
    for row in payload["pnl"]:
        for month, amount in zip(payload["months"], row["amounts"], strict=True):
            expected[(row["accountCode"], month)] += Decimal(str(amount)).quantize(Decimal("0.01"))
    rows = fetch_all(
        scratch,
        "SELECT a.AccountCode, d.[Date], SUM(p.Amount) FROM [plan].PublishedFinancials p JOIN demo.Account a ON a.AccountKey = p.AccountKey "
        "JOIN demo.[Date] d ON d.DateKey = p.DateKey WHERE p.VersionId = ? GROUP BY a.AccountCode, d.[Date]",
        version,
    )
    got = {(code, day.isoformat()): total for code, day, total in rows}
    assert got == dict(expected)


def test_published_arr_bridge_and_cash_identities_hold_in_rpt(scratch):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST identities")
    helpers.publish(scratch, version, session, helpers.payload_for(scratch, version))
    key = 1000 + version
    bad_bridge = fetch_all(
        scratch,
        "SELECT COUNT(*) FROM rpt.RecurringRevenue WHERE ScenarioKey = ? AND (ClosingARR <> OpeningARR + NewBusinessARR + ExpansionARR "
        "- ContractionARR - ChurnedARR OR ClosingCustomers <> OpeningCustomers + NewCustomers - ChurnedCustomers)",
        key,
    )[0][0]
    assert bad_bridge == 0
    gaps = fetch_all(
        scratch,
        "SELECT COUNT(*) FROM rpt.CashFlow c JOIN rpt.CashFlow p ON p.ScenarioKey = c.ScenarioKey AND p.DateKey = "
        "(SELECT MAX(DateKey) FROM rpt.CashFlow x WHERE x.ScenarioKey = c.ScenarioKey AND x.DateKey < c.DateKey) "
        "WHERE c.ScenarioKey = ? AND c.OpeningCash <> p.ClosingCash",
        key,
    )[0][0]
    assert gaps == 0


# ---------------------------------------------------------------- DB-10: failure leaves nothing behind
def tamper_totals(p):
    p["totals"]["revenue"] += 5


def tamper_bridge(p):
    p["arr"][0]["close"][3] += 100


def tamper_months(p):
    p["months"] = p["months"][:11]


def tamper_missing_account(p):
    p["pnl"] = [r for r in p["pnl"] if r["accountCode"] != "6220"]


def tamper_cash(p):
    p["cash"]["closing"][11] += 500


def tamper_region(p):
    p["pnl"][0]["region"] = "Atlantis"


@pytest.mark.parametrize(
    "mutate,code",
    [
        (tamper_totals, 50018),
        (tamper_bridge, 50013),
        (tamper_months, 50011),
        (tamper_missing_account, 50012),
        (tamper_cash, 50015),
        (tamper_region, 50012),
    ],
)
def test_a_bad_payload_is_rejected_and_leaves_nothing_behind(scratch, mutate, code):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST failure")
    payload = copy.deepcopy(helpers.payload_for(scratch, version))
    mutate(payload)
    with pytest.raises(pyodbc.Error, match=rf"\({code}\)"):
        helpers.publish(scratch, version, session, payload)
    scratch.rollback()
    assert status(scratch, version) == "Draft"
    assert set(counts(scratch, version).values()) == {0}
    assert fetch_all(scratch, "SELECT COUNT(*) FROM rpt.Scenario WHERE ScenarioKey = ?", 1000 + version)[0][0] == 0


def test_invalid_json_is_rejected(scratch):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST json")
    with pytest.raises(pyodbc.Error, match=r"\(50010\)"):
        helpers.execute(
            scratch,
            "EXEC [plan].usp_PublishVersion @VersionId = ?, @SessionId = ?, @PayloadJson = ?, @PublishedBy = 'T'",
            version, session, "{not json",
        )  # fmt: skip
    scratch.rollback()
    assert status(scratch, version) == "Draft"


# ---------------------------------------------------------------- ownership and status rules
def test_another_session_cannot_publish_the_version(scratch):
    owner, other = helpers.new_session(scratch), helpers.new_session(scratch)
    version = helpers.draft_version(scratch, owner, "TEST owner")
    with pytest.raises(pyodbc.Error, match=r"\(50003\)"):
        helpers.publish(scratch, version, other, helpers.payload_for(scratch, version))
    scratch.rollback()
    assert status(scratch, version) == "Draft"


def test_a_published_version_cannot_be_published_again(scratch):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST twice")
    payload = helpers.payload_for(scratch, version)
    helpers.publish(scratch, version, session, payload)
    with pytest.raises(pyodbc.Error, match=r"\(50002\)"):
        helpers.publish(scratch, version, session, payload)
    scratch.rollback()


# ---------------------------------------------------------------- DB-11: limits and the cap
def test_the_fourth_publish_of_a_session_on_one_day_is_rejected(scratch):
    session = helpers.new_session(scratch)
    versions = [helpers.draft_version(scratch, session, f"TEST limit {n}") for n in range(4)]
    for version in versions[:3]:
        helpers.publish(scratch, version, session, helpers.payload_for(scratch, version))
    with pytest.raises(pyodbc.Error, match=r"\(50004\)"):
        helpers.publish(scratch, versions[3], session, helpers.payload_for(scratch, versions[3]))
    scratch.rollback()
    assert status(scratch, versions[3]) == "Draft"


def test_visitor_versions_above_the_cap_are_archived_oldest_first_and_official_versions_never(scratch):
    helpers.execute(scratch, "UPDATE [plan].Setting SET SettingValue = '2' WHERE SettingKey = 'Publish.KeepVisitorVersions'")
    scratch.commit()
    try:
        versions = []
        for n in range(4):
            session = helpers.new_session(scratch)
            version = helpers.draft_version(scratch, session, f"TEST cap {n}")
            helpers.publish(scratch, version, session, helpers.payload_for(scratch, version))
            versions.append(version)
        assert [status(scratch, v) for v in versions] == ["Archived", "Archived", "Published", "Published"]
        assert set(counts(scratch, versions[0]).values()) == {0}, "archived rows are removed from rpt"
        official = fetch_all(scratch, "SELECT [Status] FROM [plan].ForecastVersion WHERE IsOfficial = 1")
        assert official and {r[0] for r in official} == {"Published"}
    finally:
        helpers.execute(scratch, "UPDATE [plan].Setting SET SettingValue = '20' WHERE SettingKey = 'Publish.KeepVisitorVersions'")
        scratch.commit()


def test_archive_version_rules(scratch):
    owner = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, owner, "TEST archive")
    helpers.publish(scratch, version, owner, helpers.payload_for(scratch, version))
    official_id = fetch_all(scratch, "SELECT TOP 1 VersionId FROM [plan].ForecastVersion WHERE IsOfficial = 1")[0][0]
    with pytest.raises(pyodbc.Error, match=r"\(50022\)"):  # official versions are never archived
        helpers.execute(scratch, "EXEC [plan].usp_ArchiveVersion @VersionId = ?, @SessionId = NULL", official_id)
    scratch.rollback()
    helpers.execute(scratch, "EXEC [plan].usp_ArchiveVersion @VersionId = ?, @SessionId = ?", version, owner)
    scratch.commit()
    assert status(scratch, version) == "Archived"
    assert set(counts(scratch, version).values()) == {0}
    assert fetch_all(scratch, "SELECT COUNT(*) FROM rpt.Scenario WHERE ScenarioKey = ?", 1000 + version)[0][0] == 0
    with pytest.raises(pyodbc.Error, match=r"\(50024\)"):  # only a published version can be archived
        helpers.execute(scratch, "EXEC [plan].usp_ArchiveVersion @VersionId = ?, @SessionId = ?", version, owner)
    scratch.rollback()
