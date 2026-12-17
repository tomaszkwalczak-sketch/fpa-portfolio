"""The publish window's name (milestone 4.10i): it starts as the name of the scenario that is published, follows the scenario switch of the
window until the visitor types a name of their own, and is still editable. Nothing is published here."""

from __future__ import annotations

import flow
from playwright.sync_api import expect
from test_publish_flow import page  # noqa: F401  (fixture)


def test_the_name_starts_as_the_scenario_and_follows_it_until_you_type_your_own(page, site, database):  # noqa: F811
    flow.open_app(page, site)
    flow.change_a_driver(page)
    dialog = flow.open_publish_dialog(page)
    name = dialog.locator("input").nth(0)
    expect(name).to_have_value("Base scenario")
    expect(dialog).to_contain_text("It will be called “Base scenario · v")

    # the switch in the window changes the published scenario, and the name follows while it is still the suggestion
    switch = dialog.get_by_role("group", name="Scenario to publish")
    switch.get_by_role("button", name="Upside", exact=True).click()
    expect(name).to_have_value("Upside scenario")
    switch.get_by_role("button", name="Downside", exact=True).click()
    expect(name).to_have_value("Downside scenario")

    # a name of your own stays when the scenario changes
    name.fill("My own name")
    switch.get_by_role("button", name="Base", exact=True).click()
    expect(name).to_have_value("My own name")
    expect(dialog.get_by_test_id("dialog-you-publish")).to_contain_text("You publish: Base scenario")
    dialog.get_by_role("button", name="Cancel").click()
    assert page.problems == []
