"""The command the owner runs against the live site (prod_run.py), tried on the local app: it publishes, hides its version again,
and does nothing at all near a Power BI refresh or when the version could not be hidden."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import hide_version
import prod_run
import pytest

TIMES = ["08:00", "10:00", "23:00"]


@pytest.mark.parametrize(
    "utc, near",
    [
        ("2026-12-11 06:41", "08:00"),  # 07:41 in Warsaw: 19 minutes before
        ("2026-12-11 07:09", "08:00"),  # 9 minutes after: the refresh may still be reading
        ("2026-12-11 07:30", None),
        ("2026-12-11 22:05", "23:00"),  # 23:05
        ("2026-12-11 22:30", None),
        ("2026-06-11 05:45", "08:00"),  # summer time: UTC+2
    ],
)
def test_no_run_near_a_refresh(utc, near):
    now = dt.datetime.fromisoformat(utc).replace(tzinfo=dt.UTC)
    assert prod_run.near_a_refresh(now, TIMES) == near


def test_a_refresh_just_after_midnight_counts_from_the_evening_before():
    now = dt.datetime(2026, 12, 11, 22, 50, tzinfo=dt.UTC)  # 23:50 in Warsaw
    assert prod_run.near_a_refresh(now, ["00:05"]) == "00:05"


def _no_browser(monkeypatch):
    import playwright.sync_api

    def refuse():
        raise AssertionError("no browser may be opened")

    monkeypatch.setattr(playwright.sync_api, "sync_playwright", refuse)


def test_near_a_refresh_nothing_happens(monkeypatch, capsys):
    _no_browser(monkeypatch)
    monkeypatch.setattr(prod_run, "near_a_refresh", lambda now, times: "10:00")
    monkeypatch.setattr(prod_run, "_azure_database", lambda: pytest.fail("the database must not be asked"))
    assert prod_run.main(["--yes"]) == 1
    assert "10:00" in capsys.readouterr().out


def test_nothing_is_published_if_it_could_not_be_hidden(monkeypatch, capsys):
    import migrate

    def unreachable(conn_string=None):
        raise OSError("blocked by the firewall")

    _no_browser(monkeypatch)
    monkeypatch.setattr(prod_run, "near_a_refresh", lambda now, times: None)
    monkeypatch.setattr(prod_run, "_azure_database", lambda: "not used")
    monkeypatch.setattr(migrate, "connect", unreachable)
    assert prod_run.main(["--yes"]) == 1
    assert "nothing was done" in capsys.readouterr().out


@pytest.mark.parametrize(
    "shown, code, says",
    [
        ("Checking that you are a person…", 2, "blocks automated browser windows"),
        ("We could not confirm that you are a person. Please reload the page and try again.", 2, "blocks automated browser windows"),
        ("The forecast engine did not answer. Please try again.", 1, "did not open in time"),
    ],
)
def test_a_run_that_cannot_get_in_says_why_and_publishes_nothing(monkeypatch, capsys, shown, code, says):
    import flow
    import migrate

    def stuck(page, site, wait_ms):
        page.set_content(f'<div data-testid="data-gate">{shown}</div>')
        raise AssertionError("the figures never showed")

    monkeypatch.setattr(prod_run, "near_a_refresh", lambda now, times: None)
    monkeypatch.setattr(prod_run, "_azure_database", lambda: "not used")
    monkeypatch.setattr(prod_run, "_live_site", lambda: "https://site.example")
    monkeypatch.setattr(migrate, "connect", lambda conn_string=None: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(hide_version, "visible_versions", lambda conn: [])
    monkeypatch.setattr(flow, "open_app", stuck)
    monkeypatch.setattr(flow, "publish", lambda *args: pytest.fail("nothing may be published"))
    monkeypatch.setattr(prod_run, "hide_own", lambda conn, since: pytest.fail("there is nothing to hide"))
    assert prod_run.main(["--yes"], headless=True) == code
    said = capsys.readouterr().out
    assert says in said and "published nothing" in said.replace("nothing was published", "published nothing"), said
    assert "PASS" not in said and "FAIL" not in said


def test_the_whole_command_publishes_and_hides(site, database, monkeypatch, capsys):
    import migrate

    monkeypatch.setattr(prod_run, "near_a_refresh", lambda now, times: None)
    monkeypatch.setattr(prod_run, "_azure_database", lambda: database)
    monkeypatch.setattr(prod_run, "_live_site", lambda: site)
    assert prod_run.main(["--yes"], headless=True) == 0
    said = capsys.readouterr().out
    assert "Hidden again: 1 test version(s)." in said and said.rstrip().endswith("PASS"), said
    conn = migrate.connect(database)
    try:
        assert not [row for row in hide_version.visible_versions(conn) if row[2] == prod_run.NICKNAME]
    finally:
        conn.close()
