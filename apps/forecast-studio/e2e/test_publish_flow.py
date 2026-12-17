"""FS-53 on a throw-away database: the whole app in a real browser, from opening it to the success card.

    FINANCEHUB_CONN=...  python -m pytest apps/forecast-studio/e2e

It builds FinanceHub_e2e itself (build_db.py), builds the website and starts both. Nothing leaves the machine except the bot
check, which uses Cloudflare's test keys. Claude is a local stand-in. On failure see e2e/out/ (screenshot, trace, API log).
"""

from __future__ import annotations

import datetime as dt
import re

import flow
import prod_run
import pytest
import stack
from playwright.sync_api import expect, sync_playwright


@pytest.fixture
def page(site, request):
    with sync_playwright() as driver:
        browser = driver.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        context.tracing.start(screenshots=True, snapshots=True)
        tab = context.new_page()
        problems: list[str] = []
        # Cloudflare's own widget writes warnings and errors of its own; only the app's count

        def keep(message):
            if message.type == "error" and "challenges.cloudflare.com" not in message.location.get("url", ""):
                problems.append(message.text)

        tab.on("console", keep)
        tab.on("pageerror", lambda error: problems.append(str(error)))
        tab.on("response", lambda r: r.status >= 500 and problems.append(f"{r.status} {r.url}"))
        tab.problems = problems
        yield tab
        report = getattr(request.node, "report", None)
        if report is None or report.failed:
            stack.OUT.mkdir(exist_ok=True)
            tab.screenshot(path=stack.OUT / "failure.png", full_page=True)
            context.tracing.stop(path=stack.OUT / "trace.zip")
        browser.close()


def test_open_change_adjust_publish(page, site, database, claude):
    started = dt.datetime.now(dt.UTC).replace(tzinfo=None, microsecond=0)
    flow.open_app(page, site)
    flow.change_a_driver(page)
    flow.add_an_adjustment(page)

    # the AI path, with the stand-in: the text is shown only because it passes the real checker
    flow.open_page(page, "pl")
    commentary = page.get_by_test_id("commentary")
    asked_before = len(claude.requests)  # the stand-in is shared by every test of the session
    commentary.get_by_role("button", name="Write with AI").click(timeout=flow.SLOW)
    expect(commentary.get_by_test_id("commentary-source")).to_contain_text("Written by AI", timeout=flow.SLOW)
    assert len(claude.requests) == asked_before + 1, "the app must have asked the stand-in, once"

    # the page says which one scenario goes to Power BI, and follows the scenario switch
    flow.open_page(page, "publish")
    line = page.get_by_test_id("you-publish")
    expect(line).to_contain_text("You publish: Base scenario.", timeout=flow.SLOW)
    expect(line).to_contain_text("Upside and Downside are not published.")
    page.get_by_test_id("version-pill").click()
    page.get_by_role("dialog", name="Version and scenario").get_by_role("button", name="Upside", exact=True).click()
    page.keyboard.press("Escape")
    expect(line).to_contain_text("You publish: Upside scenario.", timeout=flow.SLOW)
    expect(line).to_contain_text("Base and Downside are not published.")
    page.get_by_test_id("version-pill").click()
    page.get_by_role("dialog", name="Version and scenario").get_by_role("button", name="Base", exact=True).click()
    page.keyboard.press("Escape")
    expect(line).to_contain_text("You publish: Base scenario.", timeout=flow.SLOW)

    card = flow.publish(page, prod_run.NAME, prod_run.NICKNAME)
    assert re.search(r"Revenue.*€", card, re.S), card
    assert "You published: Base scenario. Only this scenario is in Power BI" in card, card

    # what the live-site run does afterwards: it hides its own version and nothing else
    import migrate  # noqa: PLC0415  (on the path after build_db)

    conn = migrate.connect(database)
    try:
        assert prod_run.hide_own(conn, since=started) == 1
        assert prod_run.hide_own(conn, since=started) == 0
        official = "SELECT COUNT(*) FROM [plan].[ForecastVersion] WHERE [Status] = N'Published' AND IsOfficial = 1"
        assert conn.cursor().execute(official).fetchone()[0] >= 3, "the official versions stay"
    finally:
        conn.close()
    page.reload()
    expect(page.get_by_test_id("success-card")).to_contain_text("no longer shown in Power BI", timeout=flow.SLOW)
    assert page.problems == []


def test_a_draft_is_saved_before_a_new_version_replaces_it_then_opened_and_deleted(page, site, database, claude):
    flow.open_app(page, site)
    flow.change_a_driver(page)
    price = page.get_by_label("Price increase at January renewals, %")
    changed = price.input_value()  # change_a_driver left the Drivers page open

    # "Start again with…" does not ask while nothing is set aside: the changes wait under Work on as "Unsaved draft"
    dialog = page.get_by_test_id("save-first")
    page.locator("button.pill").click()
    page.get_by_role("button", name="Start again with…").click()
    page.get_by_role("button", name="The default drivers").click()
    expect(price).not_to_have_value(changed, timeout=flow.SLOW)
    expect(dialog).to_be_hidden()
    page.locator("button.pill").click()
    expect(page.get_by_test_id("work-unsaved")).to_contain_text("Unsaved draft", timeout=flow.SLOW)
    page.keyboard.press("Escape")

    # a second set of changes: now the place is taken and both have changes, so it asks first
    default = price.input_value()
    second = f"{float(default) + 5:g}"
    set_price(page, second)
    page.locator("button.pill").click()
    page.get_by_role("button", name="Start again with…").click()
    page.get_by_role("button", name="The default drivers").click()
    expect(dialog).to_contain_text("Save your current draft first?", timeout=flow.SLOW)
    expect(dialog).to_contain_text("already have an “Unsaved draft” set aside")
    dialog.get_by_label("Name").fill("E2E saved draft")
    dialog.get_by_role("button", name="Save and continue").click()
    expect(dialog).to_be_hidden(timeout=flow.SLOW)

    # the new version starts from the defaults, so there is nothing more to lose: no question this time
    expect(price).to_have_value(default, timeout=flow.SLOW)
    page.locator("button.pill").click()
    page.get_by_role("button", name="Start again with…").click()
    page.get_by_role("button", name="The default drivers").click()
    expect(dialog).to_be_hidden()

    # it is listed under Publish → History
    flow.open_page(page, "publish")
    page.get_by_role("button", name="History").click()
    saved = page.get_by_test_id("saved-drafts")
    expect(saved).to_contain_text("E2E saved draft", timeout=flow.SLOW)

    # open it: a copy becomes the draft (the changed driver is back), the saved one stays
    saved.get_by_role("button", name="Open E2E saved draft").click()
    expect(saved.get_by_text("Opened")).to_be_visible(timeout=flow.SLOW)
    flow.open_page(page, "drivers")
    expect(price).to_have_value(second, timeout=flow.SLOW)
    flow.open_page(page, "publish")
    page.get_by_role("button", name="History").click()
    expect(saved).to_contain_text("E2E saved draft")

    # delete it, after a question
    saved.get_by_role("button", name="Delete E2E saved draft").click()
    saved.get_by_role("button", name="Yes, delete").click()
    expect(saved).to_contain_text("Nothing saved yet", timeout=flow.SLOW)
    assert page.problems == []


def set_price(page, value: str) -> None:
    box = page.get_by_label("Price increase at January renewals, %")
    box.fill(value)
    box.blur()
    expect(page.get_by_role("status").filter(has_text="Saved")).to_be_visible(timeout=flow.SLOW)


def test_an_unsaved_draft_waits_under_work_on_and_swaps_back_and_a_new_visit_starts_clean(page, site, database, claude):
    flow.open_app(page, site)
    flow.change_a_driver(page)
    price = page.get_by_label("Price increase at January renewals, %")
    one = price.input_value()
    pill = page.get_by_test_id("version-pill")
    menu = page.get_by_role("dialog", name="Version and scenario")
    dialog = page.get_by_test_id("save-first")

    pill.click()
    page.get_by_role("button", name="Save as…").click()
    dialog.get_by_label("Name").fill("E2E switch")
    dialog.get_by_role("button", name="Save", exact=True).click()
    expect(dialog).to_be_hidden(timeout=flow.SLOW)

    # more changes on top of the saved ones: opening the saved draft sets them aside, without a question
    two = f"{float(one) + 3:g}"
    set_price(page, two)
    pill.click()
    menu.locator('[data-testid^="work-saved-"]').first.click()
    expect(price).to_have_value(one, timeout=flow.SLOW)
    expect(dialog).to_be_hidden()
    pill.click()
    expect(page.get_by_test_id("work-unsaved")).to_contain_text("Not saved anywhere yet")
    page.keyboard.press("Escape")

    # changes on the opened copy too: both have changes; swapping needs no question and loses nothing, in both directions
    three = f"{float(one) + 6:g}"
    set_price(page, three)
    pill.click()
    page.get_by_test_id("work-unsaved").click()
    expect(price).to_have_value(two, timeout=flow.SLOW)
    pill.click()
    page.get_by_test_id("work-unsaved").click()
    expect(price).to_have_value(three, timeout=flow.SLOW)
    assert page.evaluate("localStorage.getItem('fs.parked') !== null")

    # F5 keeps both
    page.reload()
    expect(price).to_have_value(three, timeout=flow.SLOW)
    pill.click()
    expect(page.get_by_test_id("work-unsaved")).to_be_visible(timeout=flow.SLOW)
    page.keyboard.press("Escape")
    expect(page.get_by_test_id("clean-start-notice")).to_have_count(0)

    # a new visit after more than two idle hours starts from a clean Base, says so, and keeps the saved drafts
    page.evaluate("localStorage.setItem('fs.seen', String(Date.now() - 3 * 60 * 60 * 1000))")
    page.reload()
    notice = page.get_by_test_id("clean-start-notice")
    expect(notice).to_contain_text("Starting from a clean Base. Your saved drafts are under Work on.", timeout=flow.SLOW)
    expect(price).not_to_have_value(three)
    expect(price).not_to_have_value(two)
    assert page.evaluate("localStorage.getItem('fs.parked')") is None
    pill.click()
    expect(page.get_by_test_id("work-unsaved")).to_have_count(0)
    expect(menu.get_by_text("E2E switch")).to_be_visible(timeout=flow.SLOW)
    page.keyboard.press("Escape")
    notice.get_by_role("button", name="Dismiss").click()
    expect(notice).to_have_count(0)
    page.reload()  # said once: the next reload within two hours does not repeat it
    expect(price).to_be_visible(timeout=flow.SLOW)
    expect(page.get_by_test_id("clean-start-notice")).to_have_count(0)
    assert page.problems == []


def test_an_ai_request_says_how_it_was_read_stays_in_the_history_and_leaves_base_alone(page, site, database, claude):
    flow.open_app(page, site)
    flow.open_page(page, "scenarios")
    pill = page.get_by_test_id("version-pill")
    box = page.get_by_test_id("ai-box")
    request = "We hire 20 people in the first forecast month only"
    box.get_by_label("Describe a scenario in plain English").fill(request)
    box.get_by_role("button", name="Generate").click()
    result = box.get_by_test_id("ai-result")
    expect(result).to_be_visible(timeout=flow.SLOW)
    read = r"Read as: Set to 20 hires in \w{3} \d{2} only; the other months stay as in Base"
    expect(result.get_by_test_id("ai-read")).to_contain_text(re.compile(read))

    # after Apply: Base is unchanged, and the page says how to see the new scenario everywhere
    box.get_by_role("button", name="Apply as new scenario").click()
    added = box.get_by_test_id("ai-added")
    expect(added).to_contain_text("Base is unchanged")
    expect(added).to_contain_text("every page still shows Base")
    expect(pill).to_contain_text("Base")
    added.get_by_role("button", name="Show on all pages").click()
    expect(added).to_contain_text("now shown on every page")
    expect(pill).to_contain_text("AI scenario 1")

    # the request stays in the history, with what became of it; it is there again after a reload
    page.reload()
    history = page.get_by_test_id("ai-history")
    expect(history).to_contain_text(request, timeout=flow.SLOW)
    expect(history).to_contain_text("Applied as “AI scenario 1")
    history.get_by_role("button", name=re.compile("We hire 20")).click()
    expect(history.get_by_test_id("ai-history-entry").get_by_test_id("ai-read")).to_contain_text("Set to 20 hires")
    assert request in page.evaluate("localStorage.getItem('fs.aiHistory')")

    # "Clear history" empties it
    history.get_by_role("button", name="Clear history").click()
    expect(page.get_by_test_id("ai-history")).to_have_count(0)
    assert page.evaluate("localStorage.getItem('fs.aiHistory')") is None
    assert page.problems == []


def test_the_version_menu_saves_as_looks_at_a_published_version_and_comes_back(page, site, database, claude):
    flow.open_app(page, site)
    flow.change_a_driver(page)
    flow.add_an_adjustment(page)
    flow.open_page(page, "drivers")
    price = page.get_by_label("Price increase at January renewals, %")
    changed = price.input_value()

    # "Save as…" at any time, with nothing being started
    pill = page.get_by_test_id("version-pill")
    pill.click()
    page.get_by_role("button", name="Save as…").click()
    dialog = page.get_by_test_id("save-first")
    expect(dialog).to_contain_text("Save your draft as…", timeout=flow.SLOW)
    dialog.get_by_label("Name").fill("E2E menu")
    dialog.get_by_role("button", name="Save", exact=True).click()
    expect(dialog).to_be_hidden(timeout=flow.SLOW)
    pill.click()
    listed = page.get_by_role("dialog", name="Version and scenario").get_by_text("E2E menu")  # under Work on, not the "Saved" message
    expect(listed).to_be_visible(timeout=flow.SLOW)
    expect(page.get_by_test_id("work-draft")).not_to_contain_text("· Draft")  # "Your draft", not "Your draft · Draft" (4.11b)
    expect(page.get_by_test_id("compare-budget")).to_contain_text("locked")  # not a button: it cannot be opened
    expect(page.locator("button[data-testid='compare-budget']")).to_have_count(0)

    # the official forecasts so far were made by the earlier sample engine: the row is switched off and says from when it works
    official = page.get_by_test_id("compare-official")
    expect(official).to_have_attribute("aria-disabled", "true")
    expect(official).to_contain_text(re.compile(r"viewable from FC [A-Z][a-z]{2}-\d\d"))
    expect(official).to_have_attribute("title", re.compile(r"^Viewable from FC "))
    official.click(force=True)
    expect(page.get_by_test_id("view-bar")).to_have_count(0)

    # your own published version can be looked at on every page, read-only
    flow.publish(page, prod_run.NAME, prod_run.NICKNAME)
    pill.click()
    mine = page.get_by_test_id(re.compile(r"^compare-mine-\d+$"))  # one row per published version: its name and the day (4.11b)
    expect(mine).to_have_count(1, timeout=flow.SLOW)
    expect(mine).to_contain_text(re.compile(r"\(published \d{1,2} [A-Z][a-z]{2} \d{4}\)"))
    expect(mine).not_to_contain_text("yours")
    mine.click()
    bar = page.get_by_test_id("view-bar")
    expect(bar).to_contain_text("Viewing", timeout=flow.SLOW)
    expect(bar).to_contain_text("read-only")
    expect(pill).to_contain_text("Read-only")
    expect(bar).to_contain_text("compared with the last official forecast")  # as the pages do for your own version
    flow.open_page(page, "publish")
    expect(page.get_by_test_id("publish-blocked")).to_be_visible(timeout=flow.SLOW)
    flow.open_page(page, "drivers")
    expect(price).to_have_value(changed, timeout=flow.SLOW)  # the published version holds what was published
    expect(price).to_be_disabled()  # the inputs look and act read-only, not only refuse a change afterwards
    expect(page.get_by_test_id("readonly-note")).to_contain_text("Read-only")

    # a reload keeps the view
    page.reload()
    expect(page.get_by_test_id("view-bar")).to_contain_text("Viewing", timeout=flow.SLOW)
    expect(page.get_by_label("Price increase at January renewals, %")).to_be_disabled()

    bar = page.get_by_test_id("view-bar")
    bar.get_by_role("button", name="Back to your draft").click()
    expect(bar).to_have_count(0, timeout=flow.SLOW)
    page.reload()  # and now a reload stays on the draft
    expect(page.get_by_test_id("kpi-strip")).to_be_visible(timeout=flow.SLOW)
    expect(page.get_by_test_id("view-bar")).to_have_count(0)
    price = page.get_by_label("Price increase at January renewals, %")
    expect(price).to_have_value(changed, timeout=flow.SLOW)
    expect(price).to_be_disabled()  # the draft was published, so it is read-only too, with its own reason
    expect(page.get_by_test_id("readonly-note")).to_contain_text("is published")
    assert page.problems == [] or all("409" in p for p in page.problems), page.problems


def test_needs_attention_lands_on_the_exact_place_and_the_bar_closes(page, site, database, claude):
    flow.open_app(page, site)
    flow.add_an_adjustment(page)
    flow.add_an_adjustment(page)  # the same account and month twice: they overlap
    flow.open_page(page, "drivers")
    churn = page.get_by_label(re.compile(r"^Churn in .*, % a year$")).first
    expect(churn).to_be_visible(timeout=flow.SLOW)
    churn.fill(f"{float(churn.input_value()) * 1.6:.2f}")  # far from the last 12 months, and no comment: an unusual driver
    churn.blur()
    expect(page.get_by_role("status").filter(has_text="Saved")).to_be_visible(timeout=flow.SLOW)

    def from_home(words: str):
        page.locator('nav.rail a[data-tour="home"]').click()
        item = page.locator(".nrow").filter(has_text=words)
        expect(item).to_have_count(1, timeout=flow.SLOW)
        item.click()
        bar = page.get_by_test_id("landing-bar")
        expect(bar).to_be_visible(timeout=flow.SLOW)
        return bar

    # a covenant breach: the Cash page, the covenant card, the quarter that breaks
    bar = from_home("breaks a covenant")
    expect(page).to_have_url(re.compile(r"/cash\?.*flag=cov-"))
    expect(bar).to_contain_text("breach in")
    expect(page.get_by_test_id("covenants-card")).to_have_class(re.compile(r"landed"))
    assert page.locator("table.cov th.landed").count() >= 1
    # the breach is Downside's: the covenant card shows Downside, but the scenario shown on every page (and sent to Power BI) stays Base
    pill = page.get_by_test_id("version-pill")
    expect(pill).to_contain_text("Base")
    expect(page.get_by_role("group", name="Scenario").get_by_role("button", name="Base")).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_role("group", name="Covenants of").get_by_role("button", name="Downside")).to_have_attribute("aria-pressed", "true")
    expect(page.get_by_test_id("landing-covenant-scenario")).to_contain_text("still Base")
    bar.get_by_role("button", name="Close").click()
    expect(page.get_by_test_id("landing-bar")).to_have_count(0)
    page.locator('nav.rail a[data-tour="home"]').click()
    expect(page.locator(".nrow").first).to_be_visible(timeout=flow.SLOW)
    expect(pill).to_contain_text("Base")

    # two adjustments on one account and month: both rows are marked
    bar = from_home("Two adjustments both change")
    expect(page).to_have_url(re.compile(r"/adjust\?.*flag=ov-"))
    expect(page.locator('[data-testid="adjustment"].landed')).to_have_count(2)

    # an unusual retention rate: the churn field of that region, nothing else
    bar = from_home("churn of")
    expect(page).to_have_url(re.compile(r"/drivers\?.*field=churnA"))
    expect(page.get_by_test_id("rate-churnA")).to_have_class(re.compile(r"landed"))
    expect(page.get_by_test_id("rate-expA")).not_to_have_class(re.compile(r"landed"))

    # Close takes the bar and the marks away and leaves the page where it is
    bar.get_by_role("button", name="Close").click()
    expect(page.get_by_test_id("landing-bar")).to_have_count(0)
    expect(page.get_by_test_id("rate-churnA")).not_to_have_class(re.compile(r"landed"))
    expect(page).not_to_have_url(re.compile(r"flag="))
    assert page.problems == [] or all("409" in p for p in page.problems), page.problems
