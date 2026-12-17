"""The clicks of FS-53: open, change a driver, add an adjustment, publish, see the success card.

The same steps run on every pull request (test_publish_flow.py) and, when the owner asks, on the live site (prod_run.py).
"""

from __future__ import annotations

import re

from playwright.sync_api import Page, expect

SLOW = 90_000  # a first load or a publish can take a while (the live database is small)
REASON = "End-to-end test"


def open_page(page: Page, path: str) -> None:
    """By the menu on the left, as a visitor does."""
    page.locator(f'nav.rail a[href="/forecast/{path}"]').click()


def open_app(page: Page, site: str, wait_ms: int = SLOW) -> None:
    """Loads Home and waits until its figures show: by then the bot check has passed and a session exists."""
    page.goto(f"{site}/forecast/")
    expect(page.locator('[data-testid^="tile-"]').first).to_be_visible(timeout=wait_ms)


def change_a_driver(page: Page) -> None:
    open_page(page, "drivers")
    box = page.get_by_label("Price increase at January renewals, %")
    strip = page.get_by_test_id("kpi-strip")
    expect(box).to_be_visible(timeout=SLOW)
    before = strip.inner_text()
    box.fill(f"{float(box.input_value()) + 2:g}")
    box.blur()
    expect(strip).not_to_have_text(before, use_inner_text=True, timeout=SLOW)  # recalculated
    expect(page.get_by_role("status").filter(has_text="Saved")).to_be_visible(timeout=SLOW)


def add_an_adjustment(page: Page) -> None:
    open_page(page, "adjust")
    page.get_by_role("button", name="Add adjustment").click(timeout=SLOW)
    form = page.get_by_test_id("adjust-form")
    amount = form.get_by_label(re.compile(r"^Amount in "))
    amount.fill("5" if amount.get_attribute("aria-label") == "Amount in percent" else "25000")
    form.get_by_label("Reason").fill(REASON)
    expect(form.get_by_test_id("preview-ebitda")).to_be_visible(timeout=SLOW)  # the effect, calculated by the server
    form.get_by_role("button", name="Add adjustment").click()
    expect(form).to_be_hidden(timeout=SLOW)
    expect(page.get_by_text(REASON).first).to_be_visible()


def open_publish_dialog(page: Page):
    """Comment any warning, submit, approve, and open the publish window. Returns the dialog."""
    open_page(page, "publish")
    submit = page.get_by_role("button", name="Submit", exact=True)
    expect(page.get_by_test_id("readiness")).to_be_visible(timeout=SLOW)
    waiting = page.locator('[data-testid^="check-"]').filter(has_text="Needs your comment.")
    for _ in range(10):
        if waiting.count() == 0:
            break
        left = waiting.count()
        waiting.first.get_by_role("button", name="Comment", exact=True).click()
        page.get_by_label("Why is this acceptable?").fill("Expected: an automated test changed the plan.")
        page.get_by_role("button", name="Save", exact=True).click()
        expect(waiting).to_have_count(left - 1, timeout=SLOW)
    expect(submit).to_be_enabled(timeout=SLOW)
    submit.click()
    approve = page.get_by_role("button", name="Approve as CFO")
    expect(approve).to_be_enabled(timeout=SLOW)
    approve.click()
    actions = page.locator(".inrow").filter(has=approve)  # the page's own tab is also called Publish
    start = actions.get_by_role("button", name="Publish", exact=True)
    expect(start).to_be_enabled(timeout=SLOW)
    start.click()

    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_test_id("dialog-you-publish")).to_contain_text("You publish: ")
    return dialog


def publish(page: Page, name: str, nickname: str) -> str:
    """Comment any warning, submit, approve, publish. Returns the text of the success card."""
    dialog = open_publish_dialog(page)
    fields = dialog.locator("input")  # name, comment, nickname
    fields.nth(0).fill(name)
    fields.nth(1).fill("Automated end-to-end test")
    fields.nth(2).fill(nickname)
    send = dialog.get_by_role("button", name="Publish", exact=True)
    expect(send).to_be_enabled(timeout=SLOW)
    send.click()

    card = page.get_by_test_id("success-card")
    expect(card).to_be_visible(timeout=SLOW)
    expect(card).to_contain_text("Published.")
    expect(card).to_contain_text(name)
    expect(card.get_by_test_id("you-published")).to_contain_text("You published: ")
    return card.inner_text()
