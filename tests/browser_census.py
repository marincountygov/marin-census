#!/usr/bin/env python3
"""Exercise the Places page and a place's page in a real browser. Run: python3 tests/browser_census.py

Serves the repository over local HTTP, then checks filtering, sorting, the
open-ended and missing values, downloads, a place page, the Back button and a narrow screen.
"""
import functools
import http.server
import tempfile
import threading
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent


def require(condition, message):
    if not condition:
        raise SystemExit(f"ERROR: {message}")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def test_one_draw(browser, base):
    """The list is drawn once on load, as cards or as a table, and not at all for a link to a place."""
    context = browser.new_context(bypass_csp=True, viewport={"width": 1280, "height": 900})
    page = context.new_page()
    # Count every card and table row put in the list, so a second draw on load shows up.
    page.add_init_script('window.drawn = { "census-cards": 0, "census-rows": 0 }; new MutationObserver((changes) => changes.forEach((change) => { const key = change.target.id === "census-cards" ? "census-cards" : change.target.parentElement && change.target.parentElement.id === "census-table" && change.target.nodeName === "TBODY" ? "census-rows" : null; if (key) window.drawn[key] += [...change.addedNodes].filter((node) => node.nodeName === "LI" || node.nodeName === "TR").length; })).observe(document, { childList: true, subtree: true });')

    def load(query, ready):
        page.goto(base + query)
        page.wait_for_selector(ready)
        page.wait_for_load_state("networkidle")
        return page.evaluate("window.drawn")

    drawn = load("", "#census-cards li")
    require(drawn == {"census-cards": 32, "census-rows": 0}, f"the cards are drawn once on load: {drawn}")
    drawn = load("?view=table", "#census-table tbody tr")
    require(drawn == {"census-cards": 0, "census-rows": 32}, f"the table is drawn once on load: {drawn}")
    require(page.locator("#census-table thead th").count() == 12 and page.locator("#sort-group").is_hidden(), "a table link opens the table")
    drawn = load("?place=marin-city", "#census-place section tbody tr")
    require(drawn == {"census-cards": 0, "census-rows": 0}, f"a link to a place does not draw the list: {drawn}")
    require(page.locator("#census-place h1").inner_text() == "Marin City" and page.locator("#census-places").is_hidden(), "a link to a place opens the place")
    drawn = load("?compare=marin-city,novato", "#census-place tbody tr")
    require(drawn == {"census-cards": 0, "census-rows": 0}, f"a link to a comparison does not draw the list: {drawn}")
    drawn = load("?place=nowhere", "#census-place [role=alert]")
    require(drawn == {"census-cards": 0, "census-rows": 0}, f"an unknown place does not draw the list: {drawn}")
    context.close()


def test_cards_and_compare(browser, base, errors):
    """The shell's cards, the page each opens, and Compare."""
    context = browser.new_context(viewport={"width": 1280, "height": 900}, permissions=["clipboard-read", "clipboard-write"])
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base + "?sort=name")
    page.wait_for_selector("#census-cards li")
    require(page.locator("h1 .app-title__link").count() == 1 and page.locator("h1").count() == 1, "the list's one h1 is the app's name")

    # Back: the same sort and scroll, with focus on the card that was opened
    link = page.locator("#census-cards h3 a", has_text="Tiburon")
    link.scroll_into_view_if_needed()
    before = page.evaluate("window.scrollY")
    link.focus()
    page.keyboard.press("Enter")
    page.wait_for_selector("#census-place section tbody tr")
    expect(page.locator("#census-place h1")).to_be_focused()
    require(page.locator("h1:visible").all_inner_texts() == ["Tiburon"], "a place's one h1 is its name")
    require(page.title() == "Tiburon | Marin Census", f"a place's title is its name: {page.title()!r}")
    page.go_back()
    expect(link).to_be_focused()
    require("sort=name" in page.url and abs(page.evaluate("window.scrollY") - before) < 2, "Back keeps the sort and the scroll")
    require(page.title() == "Marin Census | Marin County", f"Back restores the list's title: {page.title()!r}")

    # Share: what happened is said on the card
    def card(name):
        return page.locator("#census-cards > li", has=page.get_by_role("link", name=name, exact=True))

    shared = card("Novato")
    shared.locator("[data-marin-action=share]").click()
    shared.locator(".menu-panel button", has_text="Copy link").click()
    expect(shared.locator(".action-status[role=status]")).to_contain_text("copied")
    require("place=novato" in page.evaluate("navigator.clipboard.readText()"), "Share copies the link to the place's page")
    require(page.locator("#census-toolbar .action-status[role=status]").inner_text() == "", "the card's message is not above the list")

    # Compare: three at most, kept by the filters and the sort
    def pick(name):
        card(name).locator("[data-marin-action=compare]").click()

    toolbar = page.locator("#census-toolbar a[data-marin-action=compare]")
    pick("Novato")
    require(toolbar.count() == 0, "one pick is not a comparison")
    expect(card("Novato").locator("[data-marin-action=compare]")).to_have_attribute("aria-pressed", "true")
    pick("Marin City")
    expect(card("Marin City").locator(".action-status[role=status]")).to_contain_text("Compare 2 places")
    expect(toolbar).to_have_attribute("aria-label", "Compare 2 places")
    page.get_by_role("button", name="Population, high to low").click()
    expect(card("Novato").locator("[data-marin-action=compare]")).to_have_attribute("aria-pressed", "true")
    pick("Belvedere")
    pick("Ross")
    expect(card("Ross").locator(".action-status[role=status]")).to_contain_text("3 is the most")
    expect(card("Ross").locator("[data-marin-action=compare]")).to_have_attribute("aria-pressed", "false")
    toolbar.click()
    page.wait_for_selector("#census-place tbody tr")
    require("compare=novato,marin-city,belvedere" in page.url, f"the address holds the picks: {page.url}")
    require(page.locator("#census-place thead th").all_inner_texts() == ["Place", "Novato", "Marin City", "Belvedere"], "a column for each place")
    require(page.locator("#census-place tbody tr").count() == 11, "area type and the ten headline measures")
    cells = page.locator("#census-place tbody tr", has_text="Median household income").locator("td").all_inner_texts()
    require("\u00b1" in cells[0] and cells[2] == "$250,000 or more", f"margins show, and an open-ended value reads as one: {cells}")
    require(page.title() == "Compare places | Marin Census", f"the comparison's title: {page.title()!r}")
    page.locator("#census-place thead a", has_text="Novato").click()
    page.wait_for_selector("#census-place section tbody tr")
    require(page.locator("#census-place h1").inner_text() == "Novato", "a name in the comparison opens its place")
    page.go_back()
    page.get_by_role("button", name="Clear comparison").click()
    expect(page.locator("#census-places")).to_be_visible()
    require("compare=" not in page.url and page.locator("#census-cards [aria-pressed=true]").count() == 0, "Clear comparison clears the picks")

    # an opened comparison link, cleared, draws the list
    page.goto(base + "?compare=ross,novato")
    page.get_by_role("button", name="Clear comparison").click()
    expect(page.locator("#census-cards li")).to_have_count(32)

    # 320 px and 200% text
    page.set_viewport_size({"width": 320, "height": 800})
    for query, ready in (("", "#census-cards li"), ("?place=marin-city", "#census-place tbody tr"), ("?compare=ross,novato,marin-city", "#census-place tbody tr")):
        page.goto(base + query)
        page.wait_for_selector(ready)
        for size in ("100%", "200%"):
            page.evaluate("(size) => { document.documentElement.style.fontSize = size; }", size)
            page.wait_for_timeout(150)
            require(not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), f"{query or 'the list'} scrolls sideways at 320 px, {size} text")
    context.close()


def main():
    handler = functools.partial(Quiet, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}/"
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        # no login: the page is open
        open_page = browser.new_page()
        open_page.goto(base)
        open_page.wait_for_selector("#census-cards li")
        require(open_page.locator(".gate").count() == 0 and open_page.locator("main").is_visible(), "the page is open with no login")
        open_page.close()

        test_one_draw(browser, base)
        test_cards_and_compare(browser, base, errors)

        context = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True, permissions=["clipboard-read", "clipboard-write"])
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(base)
        page.wait_for_selector("#census-cards li")
        cards = page.locator("#census-cards li")

        # cards are the default: a name and the population, sorted by population
        require(page.locator("#census-table").is_hidden(), "cards should be the default view")
        require(page.evaluate("document.getElementById('census-count').lineText()") == "32 results", "default list should be 32 results")
        require(page.locator("#census-places .search-sidebar").get_by_label("Census tract").is_checked() is False, "tracts should be off by default")
        require(" ".join(cards.first.locator(".app-card__title, .app-card__figures").all_inner_texts()).replace("\n", " ") == "Marin County Population 257,969", "the first card is the county with its population")
        require("American Community Survey" not in page.locator("#census-places").inner_text(), "the source is not on the list page")
        require(page.locator("#page-tabs a[aria-current=page]").inner_text() == "Places", "the Places tab is current")
        require(page.locator("#census-places .search-sidebar fieldset").count() == 1, "the filter column has Area types and nothing that changes the columns")
        page.get_by_role("button", name="Name, A to Z").click()
        require(cards.first.locator("h3").inner_text() == "Alto", "Name, A to Z starts with Alto")
        require("sort=name" in page.url, "the sort is in the address")
        page.get_by_role("button", name="Name, Z to A").click()
        require(cards.first.locator("h3").inner_text() != "Alto" and "sort=-name" in page.url, "Name, Z to A reverses it")
        page.get_by_role("button", name="Population, high to low").click()
        require(cards.first.locator("h3").inner_text() == "Marin County", "Population, high to low starts with the county")

        # the table
        page.get_by_role("button", name="Table").click()
        page.wait_for_selector("#census-table tbody tr")
        rows = page.locator("#census-table tbody tr")
        require("view=table" in page.url, "the layout is in the address")
        require(page.locator("#sort-group").is_hidden(), "the table sorts from its headings, so the sort buttons hide")
        require(rows.first.locator("th").inner_text() == "Marin County", "the county should come first")

        page.fill("#census-places .search-sidebar input[type=search]", "belvedere")
        expect(rows).to_have_count(1)
        headers = page.locator("#census-table thead th").all_inner_texts()
        cells = rows.first.locator("th, td")
        income = cells.nth(next(i for i, h in enumerate(headers) if h.startswith("Median household income")))
        rent = cells.nth(next(i for i, h in enumerate(headers) if h.startswith("Median gross rent")))
        require(income.inner_text() == "$250,000 or more", "open-ended income should read '$250,000 or more'")
        require(rent.inner_text() == "$3,500 or more", "open-ended rent should read '$3,500 or more'")
        require(len(headers) == 12, f"the table opens with 10 measures, has {len(headers) - 2}")
        page.fill("#census-places .search-sidebar input[type=search]", "")

        require(page.locator("#census-table thead th").count() == 12, "the table has the ten headline measures")

        page.locator("#census-places .search-sidebar").get_by_label("Census tract").check()
        expect(rows).to_have_count(95)
        require(page.evaluate("document.getElementById('census-count').lineText()") == "95 results", "all areas checked narrows nothing: 95 results")
        page.get_by_role("button", name="Median household income").click()
        require(page.locator('th:has(button[data-sort-key="median-household-income"])').get_attribute("aria-sort") == "ascending", "sort should be ascending")
        page.get_by_role("button", name="Median household income").click()
        require(page.locator('th:has(button[data-sort-key="median-household-income"])').get_attribute("aria-sort") == "descending", "sort should be descending")

        page.locator('#census-toolbar [data-marin-action=download]').click()
        with page.expect_download() as download:
            page.locator('#census-toolbar [data-marin-action=download] + .menu-panel button[data-format=csv]').click()
        lines = Path(download.value.path()).read_text(encoding="utf-8-sig").splitlines()
        require(len(lines) == 95 * 62 + 1, f"CSV should have a row for each place and measure, has {len(lines) - 1}")

        page.fill("#census-places .search-sidebar input[type=search]", "marin city")
        expect(rows).to_have_count(1)
        page.get_by_role("link", name="Marin City").first.click()
        page.wait_for_selector("#census-place tbody tr")
        require("place=marin-city" in page.url, "a place has its own address")
        require(page.locator("#census-place h1").inner_text() == "Marin City", "the place name is the heading")
        require(page.locator("#census-places").is_hidden(), "the list hides on a place's page")
        require("90%" in page.locator("#census-place thead").first.inner_text(), "the margin column names its confidence level")
        require("2020\u20132024" in page.locator("#census-place section").last.inner_text(), "the source names the period")
        # one table for each topic, each with a heading and a caption, and nothing to sort: the rows have different units
        require(page.locator("#census-place table").count() == 10, "the place page has a table for each topic")
        require(page.locator("#census-place section:has(table) > h2").count() == 10, "each table has a heading")
        require(page.locator("#census-place caption").first.inner_text() == "Marin City: Population and households", "each table has a caption")
        require(page.locator("#census-place .sort-button").count() == 0, "the place's tables do not sort")
        require(page.locator("#census-place tbody tr").count() == 41, "every measure has a row")
        require(page.locator('#census-place th[scope="colgroup"]').count() == 0, "no heading row is squeezed into a table")
        # the shell's buttons: Copy, Download, Share and Expand
        buttons = sorted(page.locator("#census-place .action-toolbar [data-marin-action]").evaluate_all("els => els.map(e => e.dataset.marinAction)"))
        require(buttons == ["bookmark", "copy", "download", "expand", "print", "share"], f"the place's buttons are {buttons}")
        place_bar = "#census-place .action-toolbar"
        page.locator(f"{place_bar} [data-marin-action=copy]").click()
        page.locator(f"{place_bar} [data-marin-action=copy] + .menu-panel button[data-format=markdown]").click()
        page.locator(f"{place_bar} .action-status").filter(has_text="Copied").wait_for(timeout=3000)  # Copy says so
        page.locator(f"{place_bar} [data-marin-action=download]").click()
        with page.expect_download() as place_download:
            page.locator(f"{place_bar} [data-marin-action=download] + .menu-panel button[data-format=csv]").click()
        require(place_download.value.suggested_filename == "marin-census-marin-city.csv", "the place's CSV is named for the place")
        place_lines = Path(place_download.value.path()).read_text(encoding="utf-8-sig").splitlines()
        require(len(place_lines) == 62 + 1, f"the place's CSV should have all 62 variables, has {len(place_lines) - 1}")
        page.locator(f"{place_bar} [data-marin-action=expand]").click()
        require(page.locator("#census-place.is-expanded").count() == 1, "the place's table expands")
        page.keyboard.press("Escape")
        page.go_back()
        page.wait_for_timeout(400)
        require(page.locator("#census-places").is_visible(), "Back returns to the list")

        # the Places tab is home: from a place's page it returns to the list, with the filters cleared
        page.goto(base + "?place=marin-city")
        page.wait_for_selector("#census-place tbody tr")
        page.locator('#page-tabs a[data-tab="start"]').click()
        page.wait_for_selector("#census-cards li")
        require(page.locator("#census-places").is_visible() and page.locator("#census-place").is_hidden(), "the Places tab returns to the list")
        require("place=" not in page.url, "home has no place in the address")

        # the list has no ticks: Compare is a button on each card
        page.goto(base)
        page.wait_for_selector("#census-cards li")
        require(page.locator("#census-cards input[type=checkbox]").count() == 0, "the list has no ticks")

        # Data is always the last tab
        require(page.locator("#page-tabs a").all_inner_texts() == ["Places", "Reports", "Data"], "the tabs are Places, Reports, Data: Data is last")
        # tables have a border on every cell, as Budget's do
        require(page.evaluate("getComputedStyle(document.querySelector('#census-table, #measures-table')).borderTopWidth") == "1px", "a table has a border")

        # Reports: one tool for comparing, a profile, or everything
        page.locator('#page-tabs a[data-tab="reports"]').click()
        page.wait_for_selector(".report-section")
        require(page.locator("#page-tabs a[aria-current=page]").inner_text() == "Reports", "the Reports tab is current")
        section = page.locator(".report-section").first
        preview = page.locator("#report-preview")
        require(section.locator('[data-count="places"]').inner_text() == "1 of 95 places", "the report starts on Marin County")
        require(section.locator(".report-checks--places li:visible").count() == 32, "the place list opens on the same three area types as the list")
        kinds = section.locator(".report-kinds label").all_inner_texts()
        require([k.split("\n")[0].strip() for k in kinds] == ["County", "City or town", "Census-designated place", "Census tract"], f"area types run Z to A: {kinds}")
        require(section.locator('[data-field="margins"]').evaluate("(box) => { const g = [...document.querySelectorAll('.report-section .report-group')].pop(); return !!(box.compareDocumentPosition(g) & Node.DOCUMENT_POSITION_PRECEDING); }"), "Show margins of error is at the bottom of the section")
        require(section.locator(".report-group").count() == 3, "places, measures and chart measures are in bordered groups")
        require(page.locator("#reports details").count() == 1, "a section has one accordion: its own, with no accordions inside")
        require(section.locator(".report-topic").count() == 10, "the measures run in topics")
        stacked = page.evaluate("""() => { const t = document.querySelector('.report-topic'); const l = t.querySelector('legend').getBoundingClientRect(); const u = t.querySelector('ul').getBoundingClientRect(); return u.top >= l.bottom - 1; }""")
        require(stacked, "a topic's name is above its choices, not beside them")
        require(page.evaluate("(() => { const p = document.querySelector('#report-panel'); return getComputedStyle(p).overflowY !== 'auto' && p.scrollHeight <= p.clientHeight + 1; })()"), "the builder does not scroll inside the page")
        require(page.evaluate("getComputedStyle(document.querySelector('.report-section summary')).color") == page.evaluate("getComputedStyle(document.body).color"), "the section heading is the text color, not muted")
        require(page.evaluate("document.querySelector('#report-panel').getBoundingClientRect().width") >= 320, "the builder sidebar is wide enough for its form")
        require(section.locator("ul.report-checks").evaluate_all("els => els.every(e => getComputedStyle(e).overflowY !== 'auto' && getComputedStyle(e).overflowY !== 'scroll')"), "no list scrolls")
        require("Census-designated" not in section.locator(".report-checks--places").inner_text(), "a place row shows only its name")
        section.locator('[data-kind="tract"]').first.check()
        require(section.locator(".report-checks--places li:visible").count() == 95, "the Census tract type adds the tracts")

        section.locator(".report-checks--places label", has_text="San Rafael").first.locator("input").check()
        section.locator(".report-checks--places label", has_text="Novato").first.locator("input").check()
        require("report=" in page.url and page.url.endswith("#reports"), "the report is in the address")
        head = preview.locator("thead th").all_inner_texts()
        require(head == ["Measure", "Marin County", "Novato", "San Rafael"], f"places across the top: {head}")
        section.locator('[data-kind="county"]').first.uncheck()
        head = preview.locator("thead th").all_inner_texts()
        require(head == ["Measure", "Novato", "San Rafael"], f"unchecking the County area type takes the county out of the table: {head}")
        section.locator('[data-kind="county"]').first.check()
        head = preview.locator("thead th").all_inner_texts()
        require(head == ["Measure", "Marin County", "Novato", "San Rafael"], f"and checking it brings the county back: {head}")
        require(section.locator(".report-checks--places label").evaluate_all("els => els.map(e => e.textContent.trim())").__len__() == 95 and section.locator(".report-checks--places label").first.inner_text().strip() == "Alto", "places are listed A to Z")
        require("\u00b1" in preview.locator("tbody tr").first.inner_text(), "the report shows margins of error")
        require("American Community Survey" in preview.inner_text(), "the report ends with the source")

        # the report title shows its default; the page title names each tab
        require(page.locator("#report-title").get_attribute("placeholder") == "Marin Census report", "the report title's placeholder is the default title")
        require(page.title() == "Reports | Marin Census", f"the Reports tab is titled: {page.title()!r}")

        # the report's tables look like every other table in the app
        same = page.evaluate("""() => {
            const look = (el) => { const c = getComputedStyle(el); return [c.borderTopColor, c.borderTopWidth, c.borderBottomColor, c.borderBottomWidth, c.borderLeftColor, c.borderRightColor]; };
            const reference = document.querySelector('#measures-table');
            const table = document.querySelector('#report-preview table');
            return JSON.stringify([look(table), look(table.querySelector('td'))]) === JSON.stringify([look(reference), look(reference.querySelector('td'))]);
        }""")
        require(same, "the report's tables have the same border as the other tables")
        require(preview.locator(".table-scroll table").count() == preview.locator("table").count(), "each report table is in the scrolling box")

        # Select all takes what is shown, and everything fits
        section.locator('[data-all="places"]').check()
        require(section.locator('[data-count="places"]').inner_text() == "95 of 95 places", "Select all takes every place shown")
        section.locator('[data-all="measures"]').check()
        require(section.locator('[data-count="measures"]').inner_text() == "41 of 41 measures", "Select all takes every measure")
        require(preview.locator("table").count() == 4, "95 places and 41 measures make four tables")
        require(preview.locator("tbody tr").count() == 95 * 4, "every place has a row in each table")
        require("part 1 of 4" in preview.inner_text(), "the tables are numbered")
        require("left out" not in page.locator("#report-note").inner_text(), "nothing is left out")
        section.locator('[data-all="places"]').uncheck()
        require(section.locator('[data-count="places"]').inner_text() == "0 of 95 places", "clearing Select all clears the shown places")
        section.locator('[data-kind="tract"]').first.uncheck()
        section.locator('[data-kind="county"]').first.uncheck()
        section.locator('[data-kind="cdp"]').first.uncheck()
        require(section.locator(".report-checks--places li:visible").count() == 11, "area types narrow the list to the cities and towns")
        section.locator('[data-all="places"]').check()
        require(section.locator('[data-count="places"]').inner_text() == "11 of 95 places", "Select all takes only what the area types show")

        # a section: another measure, no margins, measures across
        section.locator('[data-all="measures"]').uncheck()
        section.locator('[data-measure="homeownership-rate"]').check()
        section.locator('[data-measure="vacancy-rate"]').check()
        require(preview.locator("thead th").all_inner_texts() == ["Place", "Homeownership rate", "Vacancy rate"], "auto puts the longer of places and measures down")
        section.locator('[data-field="margins"]').uncheck()
        require("\u00b1" not in preview.inner_text(), "without margins none show")
        section.locator('[data-field="orientation"]').select_option("places")
        require(preview.locator("thead th").first.inner_text() == "Measure", "places across the top puts a measure on each row")
        require(preview.locator("table").count() == 1, "11 places across fit in one table")
        section.locator('[data-field="orientation"]').select_option("auto")
        section.locator('[data-field="margins"]').check()

        # a section opens and closes, and a closed one still says what it holds
        summary = section.locator('summary[data-summary="section"]')
        require(summary.inner_text() == "Section 1", f"the summary is just the section number: {summary.inner_text()}")
        require(section.locator("details").first.evaluate("e => e.open"), "a section opens open")
        summary.click()
        require(not section.locator("details").first.evaluate("e => e.open"), "pressing the summary closes the section")
        require(section.locator(".app-form-grid").is_hidden(), "a closed section hides its form")
        require(summary.inner_text() == "Section 1", "a closed section keeps its number")
        summary.click()
        require(section.locator(".app-form-grid").is_visible(), "pressing it again opens the section")

        # the heading follows the Title field, and goes back to the number when it is empty
        section.locator('[data-field="title"]').fill("Cities compared")
        require(summary.inner_text() == "Cities compared", f"the heading is the title typed: {summary.inner_text()}")
        require("Section 1: Cities compared" in section.locator("[data-legend=section]").inner_text(), "the group name keeps the number and adds the title")
        section.locator('[data-field="title"]').fill("")
        require(summary.inner_text() == "Section 1", "an empty title goes back to the section number")

        # the section's box is as wide as the sidebar
        widths = page.evaluate("[document.querySelector('#report-panel').getBoundingClientRect().width, document.querySelector('.report-section > details').getBoundingClientRect().width]")
        require(abs(widths[0] - widths[1]) <= 1, f"a section is the full width of the sidebar: {widths}")

        # the sidebar collapses, and Reset puts the report back
        toggle = page.locator('button[data-filter-toggle="report"]')
        require(toggle.get_attribute("aria-expanded") == "true", "the sidebar opens open")
        toggle.click()
        require(page.locator("#report-panel").is_hidden(), "the sidebar collapses")
        require(page.locator("#report-preview").is_visible(), "the report stays")
        toggle.click()
        require(page.locator("#report-panel").is_visible(), "the sidebar opens again")
        page.locator("#add-section").click()
        require(page.locator(".report-section").count() == 2, "Add section adds a section")
        page.locator("#report-title").fill("My report")
        page.locator("#reset-report").click()
        require(page.locator(".report-section").count() == 1, "Reset leaves one section")
        require(page.locator('[data-count="places"]').inner_text() == "1 of 95 places", "Reset puts the report back on Marin County")
        require(page.locator("#report-title").input_value() == "", "Reset clears the title")
        require("report=" not in page.url and "rt=" not in page.url, "Reset clears the address")
        require("Report reset" in page.locator("#report-status").inner_text(), "Reset says so")
        require(page.evaluate("document.activeElement.id") == "reset-report", "focus stays on Reset")
        # a few steps again so the rest of the flow has its report
        section = page.locator(".report-section").first
        section.locator('[data-all="places"]').check()
        section.locator('[data-all="measures"]').check()
        section.locator('[data-all="measures"]').uncheck()
        section.locator('[data-measure="homeownership-rate"]').check()
        section.locator('[data-measure="vacancy-rate"]').check()

        # outputs: Copy, Download CSV and the report file
        bar = "#report-preview-region > .action-toolbar"
        page.locator(f"{bar} [data-marin-action=copy]").click()
        page.locator(f"{bar} [data-marin-action=copy] + .menu-panel button[data-format=markdown]").click()
        markdown = page.evaluate("navigator.clipboard.readText()")
        require("| Place |" in markdown, "Copy Markdown holds the table")
        # the preview and what Copy holds are the same report: the first table's cells match
        md_rows = [[c.strip() for c in line.strip().strip("|").split(" | ")] for line in markdown.splitlines() if line.startswith("| ") and "---" not in line][: page.locator("#report-preview table").first.locator("tr").count()]
        shown_rows = page.locator("#report-preview table").first.evaluate("t => [...t.querySelectorAll('tr')].map((r) => [...r.children].map((c) => c.textContent.trim()))")
        require(md_rows == shown_rows, f"the preview matches Copy: {md_rows[:2]} vs {shown_rows[:2]}")
        page.locator(f"{bar} [data-marin-action=download]").click()
        with page.expect_download() as csv_download:
            page.locator(f"{bar} [data-marin-action=download] + .menu-panel button[data-format=csv]").click()
        csv_text = Path(csv_download.value.path()).read_text(encoding="utf-8-sig")
        require("margin of error" in csv_text.splitlines()[0], f"the CSV has a margin column: {csv_text.splitlines()[0]}")
        page.locator(f"{bar} [data-marin-action=download]").click()
        with page.expect_download() as file_download:
            page.locator(f"{bar} [data-marin-action=download] + .menu-panel button[data-format=json]").click()
        saved = Path(file_download.value.path()).read_text(encoding="utf-8")
        require('"schema": "1.0"' in saved, "the report file is a report")

        # a link to the report opens it again
        page.reload()
        page.wait_for_selector(".report-section")
        require(page.locator('[data-count="places"]').inner_text() == "32 of 95 places", "the address brings the report back")

        # open the saved file
        with tempfile.TemporaryDirectory() as folder:
            report_path = Path(folder) / "saved-report.json"
            report_path.write_text(saved, encoding="utf-8")
            page.locator("#report-file").set_input_files(str(report_path))
            page.wait_for_timeout(600)
        require("Opened" in page.locator("#report-status").inner_text(), "a saved report file opens")

        # charts: any of the section's measures, each a card drawn by the shared chart code, as in Mentions
        chart_data = "(n) => document.querySelectorAll('#report-preview .marin-chart')[n].marinChart.data"
        page.goto(base + "#reports")
        page.wait_for_selector(".report-section")
        sec = page.locator(".report-section").first
        require(sec.locator("[data-chart-group]").is_hidden(), "the chart measures show only when there is a chart")
        sec.locator("input[data-kind=cdp]").uncheck()
        sec.locator("input[data-kind=county]").uncheck()
        sec.locator('[data-all="places"]').check()
        sec.locator('[data-field="chart"]').select_option("bars")
        require(sec.locator("[data-chart-group]").is_visible(), "choosing a chart shows its measures")
        require(page.locator("#report-preview .report-chart").count() == 1, "choosing a chart charts the first measure")
        sec.locator('[data-all="chart"]').check()
        sec.locator('[data-all="chart"]').uncheck()
        require(page.locator("#report-preview .report-chart").count() == 0, "clearing the chart measures clears the charts")
        sec.locator('[data-chart-measure="poverty-rate"]').check()
        card = page.locator("#report-preview .report-chart")
        page.wait_for_selector("#report-preview .marin-chart svg[role=img]")
        require(card.count() == 1 and card.evaluate("(c) => c.classList.contains('app-card')"), "a chart is an app card, as in Mentions")
        require(card.locator("h3").text_content() == "Poverty rate by place (percent)", "the card heading is the chart's title")
        require(card.evaluate("(c) => c.querySelector('h3').nextElementSibling.matches('marin-actions[context=chart]')"), "the chart buttons are right under the heading")
        require(card.locator("svg[role=img]").get_attribute("aria-label") == "Poverty rate by place (percent)", "the chart is an image named by its title")
        sentence = card.locator(".marin-chart__summary").inner_text()
        require(sentence == "Largest: Fairfax at 12.1%, of 11 shown.", f"the shared code writes the sentence from the numbers: {sentence!r}")
        drawn = page.evaluate(chart_data, 0)
        require(drawn["unit"] == "Percent, ± 90% margin of error" and all(m for m in drawn["series"][0]["margins"]), f"each bar has its margin of error, and the line under the axis says its level: {drawn['unit']}")
        require(len(drawn["labels"]) == 11, "a bar for each place chosen")
        buttons = card.locator("marin-actions[context=chart] [data-marin-action]").evaluate_all("(list) => list.map((b) => b.dataset.marinAction)")
        require(buttons == ["copy", "download", "expand"], f"a chart has Copy, Download and Fullscreen: {buttons}")
        menus = [card.locator(f"[data-marin-action={a}] + .menu-panel button").all_text_contents() for a in ("copy", "download")]
        require(menus == [["Image", "Text", "Markdown", "JSON"], ["PNG", "SVG", "CSV", "JSON"]], f"a chart copies and downloads its picture and its data: {menus}")
        require(page.locator("#report-preview .report-chart + .table-scroll").count() == 0, "a chart has no table after it in the preview")
        with page.expect_download() as download:
            card.locator("marin-actions[context=chart] [data-marin-action=download]").click()
            card.locator("marin-actions[context=chart] [data-marin-action=download] + .menu-panel button[data-format=png]").click()
        require(download.value.suggested_filename == "Marin Census - Poverty rate by place (percent).png", f"the PNG is named: {download.value.suggested_filename}")
        require(card.locator(".marin-chart__data tbody tr").count() == 11, "the chart's Data table has the same numbers")
        card.locator("marin-actions[context=chart] [data-marin-action=expand]").click()
        require(card.evaluate("(c) => c.classList.contains('is-expanded')"), "Fullscreen opens the chart card")
        page.keyboard.press("Escape")
        require(not card.evaluate("(c) => c.classList.contains('is-expanded')"), "Escape closes it")
        # several charts: one for each measure chosen
        sec.locator('[data-chart-measure="median-age"]').check()
        require(page.locator("#report-preview .report-chart").count() == 2, "a second measure makes a second chart")
        require(sec.locator('[data-count="charts"]').inner_text() == "2 of 10 measures charted", f"the charts are counted: {sec.locator('[data-count=charts]').inner_text()}")
        titles = page.locator("#report-preview .report-chart h3").all_text_contents()
        require(titles == ["Median age by place (years)", "Poverty rate by place (percent)"], f"charts follow the order of the data: {titles}")
        sec.locator('[data-field="margins"]').uncheck()
        page.wait_for_selector("#report-preview .marin-chart svg[role=img]")
        drawn = page.evaluate(chart_data, 0)
        require(drawn["unit"] == "Years" and drawn["series"][0]["margins"] is None, f"no margins and no margin words when margins are off: {drawn['unit']}")
        sec.locator('[data-field="margins"]').check()
        sec.locator('[data-field="chart"]').select_option("columns")
        require(page.locator("#report-preview .report-chart").count() == 2, "columns keep both charts")
        require("|c|median-age.poverty-rate" in page.url.replace("%7C", "|"), f"the charts are in the address: {page.url[-80:]}")
        # a measure taken out of the section takes its chart with it
        sec.locator('[data-measure="median-age"]').uncheck()
        require(page.locator("#report-preview .report-chart").count() == 1, "removing a measure removes its chart")
        sec.locator('[data-measure="median-age"]').check()
        sec.locator('[data-chart-measure="median-age"]').check()
        page.wait_for_timeout(500)
        # Copy HTML holds each chart as a picture with its words
        page.locator(f"{bar} [data-marin-action=copy]").click()
        page.locator(f"{bar} [data-marin-action=copy] + .menu-panel button[data-format=html]").click()
        html = page.evaluate("navigator.clipboard.readText()")
        require(html.count('<img src="data:image/png;base64,') == 2 and "Poverty rate by place" in html, "Copy HTML holds both charts as pictures")
        # a chart that cannot be drawn (every place open-ended) says so instead of a zero bar
        sec.locator('[data-all="places"]').uncheck()
        sec.locator("input[data-kind=county]").check()
        sec.locator(".report-checks--places label", has_text="Marin County").first.locator("input").uncheck()
        sec.locator(".report-checks--places label", has_text="Belvedere").first.locator("input").check()
        sec.locator('[data-all="chart"]').check()
        sec.locator('[data-all="chart"]').uncheck()
        sec.locator('[data-chart-measure="median-household-income"]').check()
        require(page.locator("#report-preview .marin-chart").count() == 0 and "no exact value" in page.locator("#report-preview").inner_text(), "a chart with nothing to draw says so")

        # a report file is untrusted: markup in it is shown as text and never runs
        evil = '{"schema":"1.0","title":"<img src=x onerror=window.__xss=1>","sections":[{"type":"table","title":"<script>window.__xss=1</script>","head":["<b>Measure</b>","V"],"rows":[["<iframe src=javascript:window.__xss=1></iframe>","<a href=javascript:window.__xss=1>x</a>"]]}],"sources":[{"label":"Source <i>x</i>","url":"javascript:window.__xss=1"}]}'
        page.goto(base + "#reports")
        page.wait_for_selector(".report-section")
        with tempfile.TemporaryDirectory() as folder:
            evil_path = Path(folder) / "evil.json"
            evil_path.write_text(evil, encoding="utf-8")
            page.locator("#report-file").set_input_files(str(evil_path))
            page.wait_for_timeout(600)
        shown = page.locator("#report-preview")
        require(page.evaluate("window.__xss") is None, "markup in a report file does not run")
        require(shown.locator("img, script, iframe, b, i").count() == 0, "markup in a report file is not made into elements")
        require("<img src=x" in shown.inner_text() and "<b>Measure</b>" in shown.inner_text(), "markup in a report file is shown as text")
        require(shown.locator("a[href^=javascript]").count() == 0, "a javascript link is not kept")
        require(shown.locator("table th[scope=col]").count() >= 2, "the table keeps its headings")

        # the Data tab
        page.goto(base + "#data")
        page.wait_for_selector("#measures-table tbody tr")
        require(page.locator("#page-tabs a[aria-current=page]").inner_text() == "Data", "the Data tab is current")
        require(page.locator("#measures-table tbody tr").count() == 41, "the Data tab lists the 41 measures")
        require(page.locator("#measures-table .sort-button").count() == 3, "only the columns whose values repeat sort: Topic, Unit and Census table")
        require("American Community Survey" in page.locator("#dataset-facts").inner_text(), "the Data tab names the dataset")
        require(page.title() == "Data | Marin Census", f"the Data tab is titled: {page.title()!r}")
        require(page.locator("#data .action-toolbar button[aria-label]").count() >= 6, "the Data tab's tables have their buttons")
        page.locator('#page-tabs a[data-tab="start"]').click()
        page.wait_for_selector("#census-cards li")
        require(page.locator("#page-tabs a[aria-current=page]").inner_text() == "Places", "the Places tab brings back the list from the Data tab")

        page.goto(base + "?place=nowhere")
        expect(page.locator("#census-place [role=alert]")).to_contain_text("This place is not in the list.")
        page.get_by_role("link", name="All places").click()
        page.wait_for_selector("#census-cards li")

        page.emulate_media(color_scheme="dark")
        page.set_viewport_size({"width": 390, "height": 800})
        page.goto(base)
        page.wait_for_selector("#census-cards li")
        require(not page.evaluate("document.documentElement.scrollWidth > window.innerWidth"), "the page scrolls sideways on a phone")
        browser.close()
    server.shutdown()
    require(not errors, f"browser errors: {errors}")
    print("Places page and place page: PASS")


if __name__ == "__main__":
    main()
