"""The phone layout (milestones 5.2 and 5.3), in a real browser: a phone held upright (390 x 844) and sideways (844 x 390),
both as a touch screen with an iPhone's user agent.

Every page fits the screen (no sideways scroll of the page, no element wider than the screen outside a scroll area of its own, no console
errors, nothing showing beside a pinned first column); the tab bar replaces the rail and holds all eight pages; the version menu is a
sheet at the foot of the screen; the colour mode is three plain choices; explanations open from a small (i); the P&L opens on its
summary; Publish and the costs of Drivers are laid out for a phone; a laptop-sized window, and a tablet, are left exactly as they were.
"""

from __future__ import annotations

import flow
import pytest
from playwright.sync_api import expect, sync_playwright

WIDTH, HEIGHT = 390, 844
SIDEWAYS = (844, 390)
PHONES = [(WIDTH, HEIGHT), SIDEWAYS]
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)
ROUTES = [
    "",
    "baseline",
    "drivers",
    "drivers?tab=people",
    "drivers?tab=costs",
    "adjust",
    "scenarios",
    "cash",
    "pl",
    "publish",
    "publish?tab=history",
    "publish?tab=accuracy",
]

# every element that reaches past the right or left edge of the screen and is not inside something that scrolls sideways by itself
WIDER_THAN_SCREEN = """(width) => {
  const bad = []
  for (const el of document.querySelectorAll('body *')) {
    if (el.closest('.tabbar') || el.closest('.scrim')) continue
    const r = el.getBoundingClientRect()
    if (r.width === 0 || (r.right <= width + 1 && r.left >= -1)) continue
    let p = el.parentElement, scrolls = false
    while (p && p !== document.body) {
      const o = getComputedStyle(p).overflowX
      if (o === 'auto' || o === 'scroll' || o === 'hidden') { scrolls = true; break }
      p = p.parentElement
    }
    if (!scrolls) bad.push(el.tagName + '.' + (el.getAttribute('class') || '') + ' ' + Math.round(r.left) + '..' + Math.round(r.right))
  }
  return { scroll: document.documentElement.scrollWidth, bad: bad.slice(0, 8) }
}"""


# every scrolling table whose first column is pinned: scrolled to the far end, the pinned cells must start at the very edge of the scroll
# box (so no content can show to their left), be opaque, and be the thing you hit when you touch just inside the edge
PINNED_COLUMN = """() => {
  const bad = []
  let checked = 0
  for (const box of document.querySelectorAll('.tw')) {
    const r = box.getBoundingClientRect()
    if (r.width === 0 || r.height === 0 || box.scrollWidth <= box.clientWidth + 1) continue
    const cell = [...box.querySelectorAll('td.st, th.st')].find(
      (c) => getComputedStyle(c).position === 'sticky' && c.getBoundingClientRect().height > 0
    )
    if (!cell) continue
    box.scrollLeft = box.scrollWidth
    checked++
    const c = cell.getBoundingClientRect()
    const label = box.querySelector('table').className
    if (parseFloat(getComputedStyle(box).paddingLeft) !== 0) bad.push(label + ': the scroll box has padding on the left')
    if (Math.abs(c.left - r.left) > 1) bad.push(label + ': the pinned column starts ' + Math.round(c.left - r.left) + ' px from the edge')
    const colour = getComputedStyle(cell).backgroundColor
    if (colour === 'rgba(0, 0, 0, 0)' || colour === 'transparent') bad.push(label + ': the pinned column is see-through')
    const hit = document.elementFromPoint(Math.max(r.left + 2, 1), c.top + c.height / 2)
    if (hit && !cell.parentElement.contains(hit)) {
      bad.push(label + ': something else at the left edge: ' + hit.tagName + '.' + hit.className)
    }
    box.scrollLeft = 0
  }
  return { checked, bad }
}"""


@pytest.fixture
def make_tab(site):
    with sync_playwright() as driver:
        browser = driver.chromium.launch()

        def make(width: int = WIDTH, height: int = HEIGHT, touch: bool | None = None):
            phone = min(width, height) < 500 if touch is None else touch
            size = {"width": width, "height": height}
            context = browser.new_context(
                viewport=size, is_mobile=phone, has_touch=phone, user_agent=IPHONE if phone else None, color_scheme="light"
            )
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


def settle(tab) -> None:
    """The page has drawn: its skeleton placeholders are gone and the network is quiet."""
    expect(tab.locator("main.page .skel")).to_have_count(0, timeout=flow.SLOW)
    tab.wait_for_load_state("networkidle")
    tab.wait_for_timeout(700)  # the charts draw after their code has loaded


@pytest.mark.parametrize(("width", "height"), PHONES, ids=["upright", "sideways"])
def test_every_page_fits_the_screen(make_tab, site, width, height):
    tab = make_tab(width, height)
    flow.open_app(tab, site)
    checked = 0
    for route in ROUTES:
        tab.goto(f"{site}/forecast/{route}")
        expect(tab.locator("main.page .h1").first).to_be_visible(timeout=flow.SLOW)
        settle(tab)
        found = tab.evaluate(WIDER_THAN_SCREEN, width)
        assert found["scroll"] <= width, f"/{route}: the page scrolls sideways ({found['scroll']} px wide)"
        assert found["bad"] == [], f"/{route}: wider than the screen: {found['bad']}"
        pinned = tab.evaluate(PINNED_COLUMN)
        assert pinned["bad"] == [], f"/{route}: {pinned['bad']}"
        checked += pinned["checked"]
    assert checked >= (
        3 if width < height else 1
    )  # the check really met scrolling tables with a pinned column (sideways, fewer tables need to scroll)
    assert tab.problems == []


@pytest.mark.parametrize(("width", "height"), PHONES, ids=["upright", "sideways"])
def test_ios_is_told_not_to_enlarge_the_text(make_tab, site, width, height):
    tab = make_tab(width, height)
    flow.open_app(tab, site)
    assert tab.evaluate("getComputedStyle(document.documentElement).getPropertyValue('-webkit-text-size-adjust')") == "100%"
    assert tab.evaluate("getComputedStyle(document.documentElement).getPropertyValue('text-size-adjust')") in (
        "100%",
        "",
    )  # the standard name, where it is known


PAGES = ["Home", "Baseline", "Drivers", "Adjust", "Scenarios", "Cash", "P&L", "Publish"]


def test_the_tab_bar_holds_all_eight_pages_and_scrolls(make_tab, site):
    tab = make_tab()
    flow.open_app(tab, site)
    expect(tab.locator("nav.rail")).to_have_count(0)
    bar = tab.locator("nav.tabbar")
    expect(bar).to_be_visible()
    expect(bar.locator("a")).to_have_text(PAGES)  # the order of the work
    expect(tab.get_by_test_id("more-tab")).to_have_count(0)
    box = bar.bounding_box()
    assert box["y"] + box["height"] == pytest.approx(HEIGHT, abs=1)  # at the foot of the screen
    tabs = tab.get_by_test_id("tabs")
    assert tabs.evaluate("e => e.scrollWidth > e.clientWidth + 20")  # more pages than fit: it scrolls sideways
    expect(bar.locator(".edgefade.r")).to_have_class("edgefade r show")  # and a fade says so
    expect(bar.locator(".edgefade.l")).not_to_have_class("edgefade l show")
    bar.get_by_text("Cash").tap()
    expect(tab).to_have_url(f"{site}/forecast/cash")
    bar.get_by_text("Publish").tap()  # a page that was out of sight
    expect(tab).to_have_url(f"{site}/forecast/publish")
    tab.goto(f"{site}/forecast/publish")  # arriving on it: its tab is scrolled into view
    expect(tab.locator(".tb.on")).to_have_text("Publish")
    on = tab.locator(".tb.on").bounding_box()
    holder = tabs.bounding_box()
    assert on["x"] >= holder["x"] - 1 and on["x"] + on["width"] <= holder["x"] + holder["width"] + 1
    expect(bar.locator(".edgefade.l")).to_have_class("edgefade l show")
    assert tab.problems == []


def test_held_sideways_the_two_bars_are_slim(make_tab, site):
    tab = make_tab(*SIDEWAYS)
    flow.open_app(tab, site)
    expect(tab.locator("nav.rail")).to_have_count(0)
    expect(tab.locator("nav.tabbar a")).to_have_text(PAGES)
    top = tab.locator("header.top").bounding_box()
    bar = tab.locator("nav.tabbar").bounding_box()
    assert top["height"] + bar["height"] <= 92, f"the bars take {top['height'] + bar['height']} px of {SIDEWAYS[1]}"
    assert bar["y"] + bar["height"] == pytest.approx(SIDEWAYS[1], abs=1)
    tiles = tab.locator("[data-testid^='tile-']")
    expect(tiles.first).to_be_visible(timeout=flow.SLOW)
    tops = {round(tiles.nth(i).bounding_box()["y"]) for i in range(min(tiles.count(), 4))}
    assert len(tops) == 1  # four tiles in one row
    assert tab.evaluate("document.documentElement.scrollWidth") <= SIDEWAYS[0]
    assert tab.problems == []


def test_the_version_menu_is_a_sheet_at_the_foot_of_the_screen(make_tab, site):
    tab = make_tab()
    flow.open_app(tab, site)
    tab.get_by_test_id("version-pill").tap()
    sheet = tab.locator(".pop")
    expect(sheet).to_be_visible()
    box = sheet.bounding_box()
    assert box["x"] == pytest.approx(0, abs=1) and box["width"] == pytest.approx(WIDTH, abs=1)
    assert box["y"] + box["height"] == pytest.approx(HEIGHT, abs=1)
    expect(sheet.get_by_text("Save as…")).to_be_visible()  # the button that was cut off at the edge
    tab.locator(".scrim").first.tap(position={"x": 190, "y": 80})
    expect(sheet).to_have_count(0)

    tab.get_by_test_id("phone-menu").tap()  # the saved state, the AI runs, the colour mode and the tour live behind the dots
    menu = tab.locator(".pop.menu")
    choice = menu.get_by_test_id("theme-choice")
    expect(choice).to_be_visible()
    expect(choice.get_by_role("button")).to_have_text(
        ["Dark", "Light", "Auto"]
    )  # three plain choices, in this order, not one button that cycles
    expect(menu).not_to_contain_text("Click for")
    mode = "document.documentElement.dataset.mode"
    assert tab.evaluate(mode) == "dark"  # a first visit is dark, whatever the device prefers
    expect(choice.get_by_test_id("theme-dark")).to_have_attribute("aria-pressed", "true")
    choice.get_by_test_id("theme-light").tap()
    assert tab.evaluate(mode) == "light"
    expect(choice.get_by_test_id("theme-light")).to_have_attribute("aria-pressed", "true")
    choice.get_by_test_id("theme-system").tap()
    assert tab.evaluate(mode) == "system"
    choice.get_by_test_id("theme-dark").tap()
    assert tab.evaluate(mode) == "dark"
    assert menu.bounding_box()["x"] >= 0 and menu.bounding_box()["x"] + menu.bounding_box()["width"] <= WIDTH
    assert tab.problems == []


def test_an_explanation_opens_from_the_i_and_closes_again(make_tab, site):
    tab = make_tab()
    flow.open_app(tab, site)
    subtitle = tab.get_by_test_id("next-subtitle")
    button = subtitle.locator(".foldbtn")
    expect(button).to_be_visible()
    expect(subtitle.locator(".foldtext")).to_have_count(0)  # closed: the figures come first
    button.tap()
    expect(subtitle.locator(".foldtext")).to_be_visible()
    button.tap()
    expect(subtitle.locator(".foldtext")).to_have_count(0)


def test_the_pl_opens_on_its_summary_and_its_row_titles_stay_in_view(make_tab, site):
    tab = make_tab()
    flow.open_app(tab, site)
    tab.goto(f"{site}/forecast/pl")
    table = tab.get_by_test_id("pl-table")
    expect(table).to_be_visible(timeout=flow.SLOW)
    summary = table.locator("thead tr:last-child th").count()
    assert summary <= 6  # the title, the year, the comparison, the variance and its percent: not twenty-odd months
    tab.get_by_role("button", name="Months").tap()
    assert table.locator("thead tr:last-child th").count() > summary + 10
    title = table.locator("tbody tr").first.locator("td.st")
    assert title.evaluate("e => getComputedStyle(e).position") == "sticky"
    colour = title.evaluate("e => getComputedStyle(e).backgroundColor")
    assert colour not in ("rgba(0, 0, 0, 0)", "transparent")  # opaque: numbers never show through
    arrow = table.locator("tbody tr").first.locator("td.st button").first  # the expand arrow sits beside the title, not above it
    label = table.locator("tbody tr").first.locator("td.st .rt")
    assert abs(arrow.bounding_box()["y"] - label.bounding_box()["y"]) <= 6
    assert arrow.bounding_box()["x"] + arrow.bounding_box()["width"] <= label.bounding_box()["x"] + 2


@pytest.mark.parametrize(("width", "height"), PHONES, ids=["upright", "sideways"])
def test_publish_has_an_even_row_of_steps_and_equal_buttons(make_tab, site, width, height):
    tab = make_tab(width, height)
    flow.open_app(tab, site)
    tab.goto(f"{site}/forecast/publish")
    tags = tab.locator(".flow .step .tag")
    expect(tags).to_have_count(4, timeout=flow.SLOW)
    boxes = [tags.nth(i).bounding_box() for i in range(4)]
    assert len({round(b["y"]) for b in boxes}) == 1  # one row
    assert len({round(b["height"]) for b in boxes}) == 1  # one height
    assert max(b["width"] for b in boxes) - min(b["width"] for b in boxes) <= 2  # one width
    assert tags.nth(2).inner_text().strip() == "Approved"  # the explanation is in the (i), not in the chip
    buttons = tab.locator(".inrow.actions .btn")
    sizes = [buttons.nth(i).bounding_box() for i in range(3)]
    assert len({round(b["height"]) for b in sizes}) == 1  # equal height
    assert len({round(b["y"]) for b in sizes}) == 1
    assert [buttons.nth(i).inner_text().split("\n")[0].strip() for i in range(3)] == ["Submit", "Approve", "Publish"]  # one line each
    assert buttons.nth(1).get_by_text("as CFO").is_visible()
    assert tab.evaluate("document.documentElement.scrollWidth") <= width
    assert tab.problems == []


def test_the_costs_are_one_card_per_account(make_tab, site):
    tab = make_tab()
    flow.open_app(tab, site)
    tab.goto(f"{site}/forecast/drivers?tab=costs")
    card = tab.locator("[data-testid='costs'] tbody tr[data-testid^='account-']:not(.off)").first
    expect(card).to_be_visible(timeout=flow.SLOW)
    box = card.bounding_box()
    select = card.locator("select").bounding_box()
    number = card.locator("input.num").bounding_box()
    assert select["width"] >= 120 and number["width"] >= 120  # nothing is cut
    for part in (select, number):
        assert part["x"] >= box["x"] and part["x"] + part["width"] <= box["x"] + box["width"] + 1
    reference = card.locator(".ref").bounding_box()
    assert reference["y"] >= number["y"] + number["height"] - 1  # "last 12 months ..." under the value
    assert card.locator("td.st").bounding_box()["y"] < select["y"]  # the account name is the card's title
    assert tab.locator("[data-testid='costs'] thead").is_hidden()
    assert tab.locator("[data-testid='costs'] tr.sep td.st").first.is_visible()  # a group name is a section title
    assert tab.evaluate("document.documentElement.scrollWidth") <= WIDTH


def test_held_sideways_the_tables_show_their_columns(make_tab, site):
    tab = make_tab(*SIDEWAYS)
    flow.open_app(tab, site)
    tab.goto(f"{site}/forecast/pl")
    table = tab.get_by_test_id("pl-table")
    expect(table).to_be_visible(timeout=flow.SLOW)
    assert tab.locator("[aria-label='Columns']").count() == 0  # no summary/months switch: the months are there
    assert table.locator("thead tr:last-child th").count() > 15
    row = table.locator("tbody tr", has_text="Gross margin %").first
    title = row.locator("td.st").bounding_box()
    first = row.locator("td:not(.st)").first.bounding_box()
    assert first["x"] >= title["x"] + title["width"] - 1  # the numbers start where the title ends: no overlap
    tab.goto(f"{site}/forecast/")
    expect(tab.get_by_test_id("next-subtitle")).to_be_visible(timeout=flow.SLOW)
    assert tab.locator("[aria-label='Columns']").count() == 0
    assert tab.locator("table.qt thead th", has_text="FY27 Q2").count() >= 1  # the quarters are shown without a tap
    assert tab.problems == []


def test_a_tablet_keeps_the_laptop_layout(make_tab, site):
    tab = make_tab(1024, 768, touch=True)
    flow.open_app(tab, site)
    expect(tab.locator("nav.rail")).to_be_visible()
    expect(tab.locator("nav.tabbar")).to_be_hidden()
    expect(tab.locator(".foldbtn")).to_have_count(0)


ALPHA = """(el) => {
  const m = getComputedStyle(el).backgroundColor.match(/[\\d.]+/g).map(Number)
  return m.length === 4 ? m[3] : 1
}"""


@pytest.mark.parametrize(("width", "height"), [(WIDTH, HEIGHT), (1440, 1000)], ids=["phone", "laptop"])
@pytest.mark.parametrize("mode", ["light", "dark"])
def test_a_pinned_cell_is_opaque_in_every_state(make_tab, site, width, height, mode):
    """The row highlight is translucent, so it must be laid over an opaque base: scrolled numbers never show behind a row title."""
    tab = make_tab(width, height)
    flow.open_app(tab, site)
    tab.evaluate(f"document.documentElement.setAttribute('data-mode', '{mode}')")
    tab.goto(f"{site}/forecast/pl")
    table = tab.get_by_test_id("pl-table")
    expect(table).to_be_visible(timeout=flow.SLOW)
    tab.evaluate(f"document.documentElement.setAttribute('data-mode', '{mode}')")
    rows = table.locator("tbody tr")
    checked = 0
    for i in range(min(rows.count(), 6)):
        cell = rows.nth(i).locator("td.st")
        assert cell.evaluate("e => getComputedStyle(e).position") == "sticky"
        assert cell.evaluate(ALPHA) == 1, f"row {i}, not highlighted"
        rows.nth(i).hover()  # the row highlight
        assert cell.evaluate(ALPHA) == 1, f"row {i}, highlighted"
        assert "gradient" in cell.evaluate(
            "e => getComputedStyle(e).backgroundImage"
        )  # the highlight is there, on top of the opaque colour
        checked += 1
    assert checked >= 4
    for head in table.locator("thead th.st").all():
        assert head.evaluate(ALPHA) == 1

    if width < 768:
        return  # on a phone the costs are cards, with nothing pinned
    tab.goto(f"{site}/forecast/drivers?tab=costs")
    costs = tab.get_by_test_id("costs")
    expect(costs).to_be_visible(timeout=flow.SLOW)
    tab.evaluate(f"document.documentElement.setAttribute('data-mode', '{mode}')")
    for selector in ("tr.sep td.st", "tr.picked td.st", "tr:not(.sep):not(.picked) td.st"):
        cell = costs.locator(f"tbody {selector}").first
        assert cell.evaluate(ALPHA) == 1, selector
        cell.hover()
        assert cell.evaluate(ALPHA) == 1, f"{selector}, hovered"


def test_the_bridges_are_lists_on_a_phone(make_tab, site):
    tab = make_tab()
    flow.open_app(tab, site)
    tab.goto(f"{site}/forecast/scenarios")
    expect(tab.get_by_test_id("bridge-sentence")).to_be_visible(timeout=flow.SLOW)
    rows = tab.locator("ul.bridgelist li")
    expect(rows.first).to_be_visible(timeout=flow.SLOW)  # the chart code loads when the page needs it
    assert rows.count() >= 3
    expect(tab.get_by_test_id("bridge-table")).to_be_hidden()


def test_a_laptop_window_is_left_as_it_was(make_tab, site):
    tab = make_tab(1440, 1000)
    flow.open_app(tab, site)
    expect(tab.locator("nav.rail")).to_be_visible()
    expect(tab.locator("nav.tabbar")).to_be_hidden()
    expect(tab.locator(".foldbtn")).to_have_count(0)
    expect(tab.get_by_test_id("next-subtitle")).to_contain_text("scenario")  # the explanation is on the page, not behind an (i)
    assert tab.evaluate("document.documentElement.scrollWidth") <= 1440
    tab.goto(f"{site}/forecast/pl")
    expect(tab.get_by_test_id("pl-table")).to_be_visible(timeout=flow.SLOW)
    assert tab.locator("[aria-label='Columns']").count() == 0  # no summary/months switch
    assert tab.problems == []
