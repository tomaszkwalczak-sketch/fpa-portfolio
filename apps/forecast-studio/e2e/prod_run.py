"""FS-53 on the live site, only when the owner asks, in a visible browser window.

Turnstile, Cloudflare's bot check, blocks automated browser windows (seen on 2026-12-11: the page stayed on "Checking that you
are a person" and showed no box to tick). The run then stops and publishes nothing. We do not try to get around the check: the
live site is checked by clicking through it by hand, and these clicks run automatically on every pull request. The command is
kept in case the check starts to accept such windows.

    az login
    powershell -File database\\tools\\allow_my_ip.ps1
    apps\\forecast-studio\\api\\.venv\\Scripts\\python apps\\forecast-studio\\e2e\\prod_run.py

When the check lets it in, it changes a driver, adds an adjustment and publishes a version called "E2E check", then hides it with
plan.usp_ArchiveVersion (database/tools/hide_version.py). It does not run near a Power BI refresh, so the version does not
reach the public report. It uses a new, empty browser profile (none of your sign-ins or cookies), does not try to get around
the bot check, and uses no AI.
"""

from __future__ import annotations

import argparse
import datetime as dt
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
for folder in (HERE, HERE.parent / "api", ROOT / "database" / "tools"):
    sys.path.insert(0, str(folder))

import hide_version  # noqa: E402

NAME, NICKNAME = "E2E check", "e2e-check"
RESOURCE_GROUP, SITE_APP = "rg-fpa-portfolio", "swa-fpa-portfolio"
BEFORE_REFRESH, AFTER_REFRESH = dt.timedelta(minutes=20), dt.timedelta(minutes=10)  # a run takes a few minutes
CHECK_WAIT_MS = 120_000  # a cold start and the bot check
# naming the profile skips Chrome's "Who's using Chrome?" window
CHROME_ARGS = ["--no-first-run", "--no-default-browser-check", "--profile-directory=Default"]
EXPECT_BLOCK = (
    "Note: Turnstile, Cloudflare's bot check, blocks automated windows. Expect this run to stop at the check and publish nothing."
)
BLOCKED = (
    "Turnstile, Cloudflare's bot check, blocks automated browser windows: the page stayed on the check, with no box to tick.\n"
    "This is expected, not a fault of the site. The run stopped and published nothing.\n"
    "Check the live site by clicking through it by hand; the same clicks are tested automatically on every pull request."
)


def near_a_refresh(now: dt.datetime, times: list[str]) -> str | None:
    """The refresh time (CET) that is too close to publish now, or None. `now` carries a time zone."""
    local = now.astimezone(ZoneInfo("Europe/Warsaw"))
    for text in times:
        hour, minute = (int(part) for part in text.split(":"))
        for day in (-1, 0, 1):
            refresh = local.replace(hour=hour, minute=minute, second=0, microsecond=0) + dt.timedelta(days=day)
            if refresh - BEFORE_REFRESH <= local <= refresh + AFTER_REFRESH:
                return text
    return None


def hide_own(conn, since: dt.datetime) -> int:
    """Hides the versions this run published (its name, its nickname, since it started). Returns how many."""
    own = [
        row
        for row in hide_version.visible_versions(conn)
        if row[1].startswith(NAME) and row[2] == NICKNAME and row[4] >= since
    ]
    for row in own:
        hide_version.hide(conn, row[0])
    return len(own)


def _az(*arguments: str) -> str:
    az = shutil.which("az")
    if not az:
        raise RuntimeError("The Azure CLI (az) is not installed.")
    done = subprocess.run([az, *arguments, "--output", "tsv"], capture_output=True, text=True)  # noqa: S603
    if done.returncode != 0:
        raise RuntimeError(f"az could not do it. Run 'az login' first.\n{done.stderr.strip()[:500]}")
    return done.stdout.strip()


def _azure_database() -> str:
    server = _az("sql", "server", "list", "--resource-group", RESOURCE_GROUP, "--query", "[0].fullyQualifiedDomainName")
    return (
        f"Driver={{ODBC Driver 18 for SQL Server}};Server=tcp:{server},1433;Database=FinanceHub;"
        "Authentication=AzureCliToken;Encrypt=yes"
    )


def _live_site() -> str:
    return "https://" + _az("staticwebapp", "show", "--name", SITE_APP, "--resource-group", RESOURCE_GROUP, "--query", "defaultHostname")


def _open_browser(driver, profile: str, headless: bool):
    """Your installed Chrome (the bundled Chromium if there is none) on a new, empty profile folder of its own: none of your
    sign-ins or cookies. Nothing about it hides that it is automated."""
    from playwright.sync_api import Error as PlaywrightError  # noqa: PLC0415

    options = {"user_data_dir": profile, "headless": headless, "args": CHROME_ARGS, "viewport": {"width": 1440, "height": 900}}
    try:
        return driver.chromium.launch_persistent_context(channel="chrome", **options)
    except PlaywrightError:
        return driver.chromium.launch_persistent_context(**options)


def _why_not_open(page) -> tuple[str, int]:
    """What to say when the app's figures never showed, and the exit code."""
    gate = page.get_by_test_id("data-gate")
    shown = " ".join(gate.first.inner_text().split()) if gate.count() else ""
    if "Checking that you are a person" in shown or "could not confirm that you are a person" in shown:
        return BLOCKED, 2
    return f"The app did not open in time, so nothing was published. The window showed: {shown or 'nothing'}", 1


def main(argv: list[str] | None = None, *, headless: bool = False) -> int:
    """`headless` is for the pull request test only; the live run is always a visible window."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--yes", action="store_true", help="do not ask before publishing")
    args = parser.parse_args(argv)

    import flow  # noqa: PLC0415  (needs Playwright)
    import migrate  # noqa: PLC0415
    from app import settings  # noqa: PLC0415
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    close = near_a_refresh(dt.datetime.now(dt.UTC), settings.refresh_times())
    if close:
        print(f"Not now: Power BI refreshes at {close} CET and could pick the test version up. Try again later.")
        return 1

    # first prove the version can be hidden afterwards: without this, nothing is published
    database = _azure_database()
    try:
        conn = migrate.connect(database)
        hide_version.visible_versions(conn)
        conn.close()
    except Exception as exc:  # noqa: BLE001
        print(f"Cannot reach the database, so nothing was done. Run database\\tools\\allow_my_ip.ps1 and try again.\n{exc}")
        return 1
    site = _live_site()

    print(f"This publishes a test version on {site}/forecast/ and hides it again a moment later.")
    print(EXPECT_BLOCK)
    if not args.yes and input("Type yes to start: ").strip().lower() != "yes":
        print("Nothing was done.")
        return 1

    started = dt.datetime.now(dt.UTC).replace(tzinfo=None, microsecond=0) - dt.timedelta(minutes=5)  # the clocks may differ a little
    passed = published = False  # published: the publish step was reached, so there may be a version to hide
    with sync_playwright() as driver, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        browser = _open_browser(driver, profile, headless)
        page = browser.pages[0] if browser.pages else browser.new_page()
        try:
            print("A browser window opened.")
            try:
                flow.open_app(page, site, wait_ms=CHECK_WAIT_MS)
            except AssertionError:
                message, code = _why_not_open(page)
                print(message)
                return code
            flow.change_a_driver(page)
            flow.add_an_adjustment(page)
            published = True
            card = flow.publish(page, NAME, NICKNAME)
            print("Success card:\n" + card)
            passed = True
        finally:
            browser.close()
            if published:  # whatever happened after that
                try:
                    conn = migrate.connect(database)
                    try:
                        count = hide_own(conn, since=started)
                    finally:
                        conn.close()
                    print(f"Hidden again: {count} test version(s).")
                except Exception as exc:  # noqa: BLE001
                    print(
                        f"COULD NOT HIDE THE TEST VERSION: {exc}\n"
                        "Hide it by hand: python database/tools/hide_version.py lists it, then run it with its number."
                    )
                    passed = False
    print("PASS" if passed else "FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")  # an old console code page must not stop the run at a "€"
    sys.exit(main())
