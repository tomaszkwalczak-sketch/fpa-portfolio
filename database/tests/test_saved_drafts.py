"""V021 (milestone 4.9): saved drafts. The name column and its rules, the procedure that deletes a saved draft, and what the
app's database role may and may not do."""

import helpers
import pytest

pyodbc = pytest.importorskip("pyodbc")  # no ODBC driver on a plain CI runner: skip this module
pytestmark = pytest.mark.db


def refused(connection, code, sql, *params):
    with pytest.raises(pyodbc.Error, match=code):
        helpers.execute(connection, sql, *params)
    connection.rollback()


def saved_draft(connection, session, name="Q1 plan", version_name="TEST saved"):
    """A saved draft with a driver set, an adjustment and an acknowledgement."""
    version = helpers.draft_version(connection, session, version_name)
    cursor = connection.cursor()
    cursor.execute("UPDATE [plan].ForecastVersion SET SavedName = ?, SavedAtUtc = SYSUTCDATETIME() WHERE VersionId = ?", name, version)
    cursor.execute("INSERT INTO [plan].DriverSet (VersionId, ScenarioId, ScenarioName, DriversJson) VALUES (?, N'base', N'Base', N'{}')", version)
    cursor.execute(
        "INSERT INTO [plan].Adjustment (VersionId, ScenarioId, AccountCode, MonthsJson, AdjType, Unit, Amount, Spread, Comment) "
        "VALUES (?, NULL, N'6040', N'[1]', N'decrease', N'pct', 5, N'perMonth', N'TEST saved')", version)
    cursor.execute("INSERT INTO [plan].Acknowledgement (VersionId, NoteId, NoteText, Comment) VALUES (?, N'n1', N'TEST note', N'TEST comment')", version)
    connection.commit()
    return version


def rows_of(connection, version):
    return [helpers.execute(connection, f"SELECT COUNT(*) FROM [plan].{table} WHERE VersionId = ?", version).fetchone()[0]
            for table in ("ForecastVersion", "DriverSet", "Adjustment", "Acknowledgement")]


def test_v021_the_limit_is_a_setting_and_existing_rows_have_no_name(scratch):
    assert helpers.execute(scratch, "SELECT SettingValue FROM [plan].Setting WHERE SettingKey = N'Draft.MaxSavedPerSession'").fetchone()[0] == "5"
    assert helpers.execute(scratch, "SELECT COUNT(*) FROM [plan].ForecastVersion WHERE SavedName IS NOT NULL AND VersionName NOT LIKE 'TEST %'").fetchone()[0] == 0


def test_v021_only_an_unpublished_visitor_draft_can_have_a_name(scratch):
    session = helpers.new_session(scratch)
    version = helpers.draft_version(scratch, session, "TEST saved rules")
    name = "UPDATE [plan].ForecastVersion SET SavedName = N'A name', SavedAtUtc = SYSUTCDATETIME() WHERE VersionId = ?"
    helpers.execute(scratch, name, version)  # a draft of a session: fine
    scratch.commit()
    refused(scratch, r"\(547\)", "UPDATE [plan].ForecastVersion SET SavedName = N'' WHERE VersionId = ?", version)
    refused(scratch, r"\(547\)", "UPDATE [plan].ForecastVersion SET SavedName = N'A name', SavedAtUtc = NULL WHERE VersionId = ? ", version)
    refused(scratch, r"\(547\)", "UPDATE [plan].ForecastVersion SET [Status] = N'Submitted' WHERE VersionId = ?", version)
    official = helpers.draft_version(scratch, None, "TEST saved official", official=True)
    refused(scratch, r"\(547\)", name, official)
    seed = helpers.draft_version(scratch, session, "TEST saved seed", seed=True)
    refused(scratch, r"\(547\)", name.replace("A name", "Another name"), seed)


def test_v021_a_name_is_used_once_per_session_but_two_sessions_may_share_it(scratch):
    one, two = helpers.new_session(scratch), helpers.new_session(scratch)
    saved_draft(scratch, one, "Q1 plan")
    saved_draft(scratch, two, "Q1 plan")
    other = helpers.draft_version(scratch, one, "TEST saved twin")
    refused(scratch, r"\(2601\)", "UPDATE [plan].ForecastVersion SET SavedName = N'Q1 plan', SavedAtUtc = SYSUTCDATETIME() WHERE VersionId = ?", other)


def test_v021_role_forecast_deletes_its_own_saved_draft_with_everything_in_it(scratch, role_user):
    session = helpers.new_session(scratch)
    version = saved_draft(scratch, session)
    with role_user("role_forecast") as cursor:
        cursor.execute("EXEC [plan].usp_DeleteSavedDraft @VersionId = ?, @SessionId = ?", version, session)
        scratch.commit()  # the role fixture rolls back what is left open when the block ends
    assert rows_of(scratch, version) == [0, 0, 0, 0]


def test_v021_it_refuses_another_session_a_working_draft_and_a_published_version(scratch, role_user):
    owner, stranger = helpers.new_session(scratch), helpers.new_session(scratch)
    saved = saved_draft(scratch, owner)
    working = helpers.draft_version(scratch, owner, "TEST saved working")
    with role_user("role_forecast") as cursor:
        for version, session in ((saved, stranger), (working, owner), (-1, owner)):
            with pytest.raises(pyodbc.Error, match="50032"):
                cursor.execute("EXEC [plan].usp_DeleteSavedDraft @VersionId = ?, @SessionId = ?", version, session)
            scratch.rollback()
    assert rows_of(scratch, saved) == [1, 1, 1, 1] and rows_of(scratch, working)[0] == 1


def test_v021_role_forecast_still_cannot_delete_versions_or_driver_sets_itself(scratch, role_user):
    version = saved_draft(scratch, helpers.new_session(scratch))
    with role_user("role_forecast") as cursor:
        for table in ("ForecastVersion", "DriverSet"):
            with pytest.raises(pyodbc.Error, match=r"\((229|262)\)"):
                cursor.execute(f"DELETE FROM [plan].{table} WHERE VersionId = ?", version)
            scratch.rollback()
        # and it can see that the column exists, which the API checks before it uses it
        assert cursor.execute("SELECT COL_LENGTH(N'plan.ForecastVersion', N'SavedName')").fetchone()[0] is not None
    assert rows_of(scratch, version) == [1, 1, 1, 1]
