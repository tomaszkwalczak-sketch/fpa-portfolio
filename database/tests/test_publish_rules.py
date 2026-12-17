"""V019 (milestone 4.7): one official version per closed month, the workflow times, the network-hash right of the jobs and the
tool that hides a visitor version."""

import datetime as dt

import helpers
import hide_version
import pytest
from conftest import fetch_all

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip this module
pytestmark = pytest.mark.db

NEW_OFFICIAL = ("INSERT INTO [plan].ForecastVersion (VersionName, AsOfDate, [Status], ForecastCase, IsOfficial) "
                "VALUES (?, ?, N'Draft', N'Base', 1)")


def refused(connection, code, sql, *params):
    with pytest.raises(pyodbc.Error, match=code):
        helpers.execute(connection, sql, *params)
    connection.rollback()


def month_after(month_end: dt.date) -> dt.date:
    first = month_end + dt.timedelta(days=1)
    return (first + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)


def test_v019_a_second_official_version_for_a_month_is_refused(scratch):
    month = helpers.free_official_month(scratch)
    helpers.draft_version(scratch, None, "TEST rules first", official=True)
    refused(scratch, r"\(2601\)", NEW_OFFICIAL, "TEST rules second", month)
    # a visitor version cannot be turned into the second official one either
    visitor = helpers.draft_version(scratch, helpers.new_session(scratch), "TEST rules visitor")
    refused(scratch, r"\(2601\)", "UPDATE [plan].ForecastVersion SET IsOfficial = 1 WHERE VersionId = ?", visitor)


def test_v019_no_official_version_for_a_month_the_roll_forward_has_not_closed(scratch):
    refused(scratch, r"\(50152\)", NEW_OFFICIAL, "TEST rules open month", month_after(helpers.as_of(scratch)))


def test_v019_an_official_version_is_dated_on_a_month_end(scratch):
    refused(scratch, r"\(547\)", NEW_OFFICIAL, "TEST rules mid month", helpers.free_official_month(scratch).replace(day=15))


def test_v019_role_forecast_can_store_the_submit_and_approve_times(scratch, role_user):
    version = helpers.draft_version(scratch, helpers.new_session(scratch), "TEST rules times")
    with role_user("role_forecast") as cursor:
        cursor.execute("UPDATE [plan].ForecastVersion SET [Status] = N'Approved', SubmittedAtUtc = SYSUTCDATETIME(), "
                       "ApprovedAtUtc = SYSUTCDATETIME() WHERE VersionId = ?", version)
        scratch.commit()
    row = fetch_all(scratch, "SELECT SubmittedAtUtc, ApprovedAtUtc FROM [plan].ForecastVersion WHERE VersionId = ?", version)[0]
    assert row[0] is not None and row[1] is not None


def test_v019_role_jobs_may_change_the_network_hash_of_a_session_and_nothing_else(scratch, role_user):
    session = helpers.new_session(scratch)
    with role_user("role_jobs") as cursor:
        cursor.execute("UPDATE app.Session SET IpHash = 'test' WHERE SessionId = ?", session)
        assert cursor.rowcount == 1
        scratch.commit()
        for assignment in ("TurnstileOk = 0", "LastSeenAtUtc = SYSUTCDATETIME()"):
            with pytest.raises(pyodbc.Error, match=r"\((229|230)\)"):
                cursor.execute(f"UPDATE app.Session SET {assignment} WHERE SessionId = ?", session)
            scratch.rollback()


def test_hide_version_removes_a_visitor_version_and_refuses_official_ones(scratch):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST rules hide")
    helpers.publish(scratch, version, session, helpers.payload_for(scratch, version))
    assert version in [row[0] for row in hide_version.visible_versions(scratch)]

    hide_version.hide(scratch, version)

    assert fetch_all(scratch, "SELECT [Status] FROM [plan].ForecastVersion WHERE VersionId = ?", version)[0][0] == "Archived"
    assert fetch_all(scratch, "SELECT COUNT(*) FROM rpt.Scenario WHERE ScenarioKey = ?", 1000 + version)[0][0] == 0
    official = fetch_all(scratch, "SELECT TOP 1 VersionId FROM [plan].ForecastVersion WHERE IsOfficial = 1 AND [Status] = N'Published'")[0][0]
    for not_hideable in (official, version):
        with pytest.raises(ValueError, match="nothing was changed"):
            hide_version.hide(scratch, not_hideable)
    assert fetch_all(scratch, "SELECT [Status] FROM [plan].ForecastVersion WHERE VersionId = ?", official)[0][0] == "Published"
