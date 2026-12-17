"""Colour mode (milestones 5.1 and 5.4): a first visit is dark whatever the device prefers; the button cycles dark (moon) -> light (sun)
-> auto (screen, follows the device) -> dark; every choice is kept across a reload; and the page has its colours from the first paint
(the colour mode is on <html> before the app starts)."""

from __future__ import annotations

import flow
import pytest
from playwright.sync_api import expect, sync_playwright

LIGHT_PAGE = "rgb(245, 246, 248)"  # --bg of the light mode
DARK_PAGE = "rgb(25, 25, 25)"  # --bg of the dark mode (#191919)


@pytest.fixture
def make_tab(site):
    with sync_playwright() as driver:
        browser = driver.chromium.launch()

        def make(scheme: str):
            context = browser.new_context(viewport={"width": 1440, "height": 1000}, color_scheme=scheme)
            tab = context.new_page()
            problems: list[str] = []

            def keep(message):  # Cloudflare's own widget writes errors of its own; only the app's count
                if message.type == "error" and "challenges.cloudflare.com" not in message.location.get("url", ""):
                    problems.append(message.text)

            tab.on("console", keep)
            tab.on("pageerror", lambda e: problems.append(str(e)))
            tab.problems = problems
            return tab

        yield make
        browser.close()


def page_colour(tab) -> str:
    return tab.evaluate("getComputedStyle(document.body).backgroundColor")


@pytest.mark.parametrize("device", ["light", "dark"])
def test_a_first_visit_is_dark_whatever_the_device_and_the_button_cycles_the_modes(make_tab, site, device):
    tab = make_tab(device)
    flow.open_app(tab, site)
    toggle = tab.get_by_test_id("theme-toggle")
    assert tab.evaluate("document.documentElement.dataset.mode") == "dark"
    assert page_colour(tab) == DARK_PAGE  # nothing was chosen, and the device does not matter
    expect(toggle).to_have_attribute("data-mode-choice", "dark")
    expect(toggle).to_have_attribute("aria-label", "Colour mode: dark. Click for light.")

    toggle.click()  # dark → light
    assert tab.evaluate("document.documentElement.dataset.mode") == "light"
    assert page_colour(tab) == LIGHT_PAGE
    expect(toggle).to_have_attribute("aria-label", "Colour mode: light. Click for auto (follows your device).")
    assert tab.evaluate("localStorage.getItem('fs.theme')") == "light"
    expect(tab.locator("canvas").first).to_be_visible()  # the chart of Home is drawn in the new mode

    # kept across a reload, and set before the app starts: the attribute is there when the first script of the page has run
    tab.reload()
    assert tab.evaluate("document.documentElement.dataset.mode") == "light"
    flow.open_app(tab, site)
    assert page_colour(tab) == LIGHT_PAGE

    toggle.click()  # light → auto: now the device decides
    assert tab.evaluate("document.documentElement.dataset.mode") == "system"
    assert page_colour(tab) == (DARK_PAGE if device == "dark" else LIGHT_PAGE)
    expect(toggle).to_have_attribute("data-mode-choice", "system")
    expect(toggle).to_have_attribute("aria-label", "Auto: follows your device. Click for dark.")
    assert tab.evaluate("localStorage.getItem('fs.theme')") == "system"
    tab.reload()  # auto is a saved choice too
    assert tab.evaluate("document.documentElement.dataset.mode") == "system"

    toggle.click()  # auto → dark
    assert tab.evaluate("document.documentElement.dataset.mode") == "dark"
    assert page_colour(tab) == DARK_PAGE
    assert tab.problems == []


def test_a_light_device_gets_dark_until_the_visitor_chooses(make_tab, site):
    tab = make_tab("light")
    flow.open_app(tab, site)
    assert page_colour(tab) == DARK_PAGE
    flow.open_page(tab, "scenarios")
    assert page_colour(tab) == DARK_PAGE
    tab.get_by_test_id("theme-toggle").click()  # dark → light
    assert page_colour(tab) == LIGHT_PAGE
    assert tab.problems == []
