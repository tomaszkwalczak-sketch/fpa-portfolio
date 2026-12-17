"""The Baseline page's comparison card in a real browser (milestone 4.10e2): the card follows the series, says plainly whether the drivers
are plausible, names the one driver that would have to change, and a click lands on that field in Drivers.

A baseline run is stored in the throw-away database for the test (flat statistics, 30% above the last year, with a band) and removed
afterwards, so the other tests see no run. The API reads the database again every two seconds in this stack (stack.py).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import flow
import pytest
from playwright.sync_api import expect
from test_publish_flow import page  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "apps" / "forecast-studio" / "jobs" / "baseline"))
import baseline_job  # noqa: E402
import baselinelib as lib  # noqa: E402

SETTLE = 3.5  # a little more than the API's two seconds


class Flat:
    """A stand-in for the statistics library: every method forecasts 1.3 times the last year's average, with a 3% band."""

    version = "e2e 1.0"

    def fit(self, method, y, horizon, band):
        level = 1.3 * sum(y[-12:]) / 12
        point = [level] * horizon
        return lib.Fit(point, [p * 0.97 for p in point] if band else None, [p * 1.03 for p in point] if band else None, seasonal=True)


@pytest.fixture
def stored_run(database):
    import migrate  # noqa: PLC0415

    conn = migrate.connect(database)
    try:
        as_of, history, forecast, series = baseline_job.load_inputs(conn)
        results = [lib.run_series(key, values, Flat()) for key, values in series.items()]
        batch = baseline_job.write_results(conn, as_of, history, forecast, results, "e" * 64, "e2e stand-in")
        time.sleep(SETTLE)
        yield batch
    finally:
        conn.cursor().execute("DELETE FROM [plan].[ModelRun]")
        conn.commit()
        conn.close()
        time.sleep(SETTLE)  # the next test must not see the run


def test_the_card_follows_the_series_and_the_link_lands_on_the_driver(page, site, stored_run):  # noqa: F811
    flow.open_app(page, site)
    flow.open_page(page, "baseline")
    card = page.get_by_test_id("gap-card")
    expect(card).to_be_visible(timeout=flow.SLOW)
    first = card.inner_text()
    expect(page.get_by_test_id("verdict")).to_contain_text("Your drivers", timeout=flow.SLOW)
    lever = page.get_by_test_id("lever")
    expect(lever).to_contain_text("churn", ignore_case=True, timeout=flow.SLOW)  # the first series is subscription revenue of a region

    # another series: the card is about that one
    page.get_by_label("Series", exact=True).select_option(label="Professional Services Revenue · All regions")
    expect(card).not_to_have_text(first, use_inner_text=True, timeout=flow.SLOW)
    expect(card).to_contain_text("professional services revenue across all regions", ignore_case=True)
    expect(page.get_by_test_id("lever")).to_contain_text("billing per consultant", ignore_case=True, timeout=flow.SLOW)

    # a cost account: its own rate
    page.get_by_label("Series", exact=True).select_option(index=5)
    expect(page.get_by_test_id("gap-card")).to_be_visible(timeout=flow.SLOW)

    # the link: the Drivers page, with a bar that says why you are there, and the field marked
    page.get_by_label("Series", exact=True).select_option(label="Professional Services Revenue · All regions")
    page.get_by_test_id("lever").get_by_role("button", name="Open this driver").click(timeout=flow.SLOW)
    expect(page.get_by_test_id("landing-bar")).to_contain_text("You came from the Baseline", timeout=flow.SLOW)
    expect(page.get_by_test_id("services-rate")).to_have_attribute("data-landed", "true", timeout=flow.SLOW)
    assert page.problems == []
