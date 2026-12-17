"""Metadata of the official versions (milestone 2.2 review): comment text and publish time (V014, seed loader, monthly job)."""

import pytest
from conftest import fetch_all

pytestmark = pytest.mark.db

PLANNED = "DATEADD(HOUR, 6, CAST(DATEADD(DAY, 3, AsOfDate) AS DATETIME2(0)))"   # the 3rd of the month after the as-of month, 06:00 UTC


def test_no_official_version_comment_says_simple(conn):
    rows = fetch_all(conn, "SELECT VersionName, Comment FROM [plan].ForecastVersion WHERE IsOfficial = 1")
    assert rows
    for name, comment in rows:
        assert "simple" not in comment.lower(), name
        assert comment == "Official monthly forecast: statistical baseline + driver assumptions", name


def test_seed_versions_are_published_on_the_third_at_six(conn):
    bad = fetch_all(conn, f"SELECT COUNT(*) FROM [plan].ForecastVersion WHERE IsOfficial = 1 AND IsSeed = 1 AND PublishedAtUtc <> {PLANNED}")
    assert bad[0][0] == 0


def test_job_versions_have_a_planned_or_a_real_publish_time(conn):
    """Every official job version except the newest one has either the planned time (it was backfilled by a catch-up inside a
    run) or the real time of the job run that published it (job-official since 4.7, the roll-forward before; a later month does not
    rewrite it). Nothing else is allowed. The run is found in app.JobRun, so the test follows whatever the live database did."""
    bad = fetch_all(conn, "SELECT v.VersionName FROM [plan].ForecastVersion v WHERE v.IsOfficial = 1 AND v.IsSeed = 0 AND v.[Status] = N'Published' "
                          "AND v.AsOfDate < (SELECT MAX(AsOfDate) FROM [plan].ForecastVersion WHERE IsOfficial = 1 AND [Status] = N'Published') "
                          "AND v.PublishedAtUtc <> DATEADD(HOUR, 6, CAST(DATEADD(DAY, 3, v.AsOfDate) AS DATETIME2(0))) "
                          "AND NOT EXISTS (SELECT 1 FROM app.JobRun j WHERE j.[Status] = N'Succeeded' "
                          "AND ((j.JobName = N'official_version' AND j.Message LIKE N'published ' + v.VersionName + N':%') "
                          "  OR (j.JobName = N'rollforward' AND j.Message LIKE N'%published:%' + v.VersionName + N'%')) "
                          "AND v.PublishedAtUtc BETWEEN DATEADD(SECOND, -1, j.StartedAtUtc) AND DATEADD(MINUTE, 1, j.FinishedAtUtc))")
    assert bad == []
