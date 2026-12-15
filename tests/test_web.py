"""End-to-end browser tests for the static dashboard in web/ (Playwright, local Chrome)."""

from __future__ import annotations

import functools
import http.server
import json
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

WEB = Path(__file__).resolve().parents[1] / "web"
DATA = json.loads((WEB / "data" / "dashboard.json").read_text())
pytestmark = pytest.mark.e2e


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args: object) -> None:  # keep test output clean
        pass


@pytest.fixture(scope="module")
def base_url() -> Iterator[str]:
    handler = functools.partial(QuietHandler, directory=str(WEB))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/"
    server.shutdown()


@pytest.fixture(scope="module")
def browser() -> Iterator[object]:
    with playwright.sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        yield b
        b.close()


@pytest.fixture
def page(browser, base_url):  # noqa: ANN001, ANN201
    ctx = browser.new_context(viewport={"width": 1366, "height": 900}, bypass_csp=True)
    pg = ctx.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.goto(base_url)
    pg.wait_for_selector("#tab-overview .fcard")
    yield pg
    ctx.close()
    assert errors == [], errors


def count_text(pg) -> int:  # noqa: ANN001
    text = pg.locator("section.panel:not([hidden]) .table-bar span.muted").last.inner_text()
    return int(text.split()[0].replace(",", ""))


def test_landing_page_shows_findings_and_kpis(page) -> None:  # noqa: ANN001
    assert page.locator(".fcard").count() == len(DATA["report"]["findings"]) == 8
    assert "125,162" in page.locator(".hero h2").inner_text()
    assert page.locator("#tab-overview svg rect").count() > 5
    assert page.locator("#status").is_hidden()


@pytest.mark.parametrize("tab", ["duplicates", "splits", "thresholds", "benford", "calendar",
                                 "round", "concentration", "about"])
def test_every_tab_renders(page, tab: str) -> None:  # noqa: ANN001
    page.click(f".tabs button[data-tab='{tab}']")
    panel = page.locator(f"#tab-{tab}")
    assert panel.is_visible()
    assert panel.locator("table tbody tr").count() > 0
    assert page.url.endswith(f"#{tab}")


def test_care_filter_matches_report_counts(page) -> None:  # noqa: ANN001
    page.click(".tabs button[data-tab='duplicates']")
    assert count_text(page) == DATA["summary"]["duplicates"]["exact_groups_noncare"] == 297
    page.uncheck("#f-care")
    assert count_text(page) == DATA["summary"]["duplicates"]["exact_groups"] == 2705


def test_drill_down_lists_the_flagged_payment_lines(page) -> None:  # noqa: ANN001
    page.click(".tabs button[data-tab='duplicates']")
    page.locator("#tab-duplicates tbody tr").first.click()
    drawer = page.locator("#drawer")
    assert drawer.is_visible()
    top = max((g for g in DATA["exact"] if not g["care"]), key=lambda g: g["value_at_risk"])
    assert top["supplier"] in page.locator("#drawer-title").inner_text()
    assert drawer.locator("tbody tr").count() == len(top["lines"])
    page.keyboard.press("Escape")
    assert drawer.is_hidden()


def test_directorate_and_supplier_filters_narrow_results(page) -> None:  # noqa: ANN001
    page.click(".tabs button[data-tab='splits']")
    before = count_text(page)
    page.locator("#tab-splits svg rect[style*='cursor']").first.click()  # bar sets directorate
    assert page.locator("#f-dir").input_value() != ""
    after_dir = count_text(page)
    assert 0 < after_dir < before
    page.fill("#f-sup", "zzzz-no-such-supplier")
    page.wait_for_function("document.querySelector('#tab-splits .table-bar span').textContent"
                           ".startsWith('0 ')")
    page.click("#f-reset")
    assert count_text(page) == before


def test_split_threshold_segments(page) -> None:  # noqa: ANN001
    page.click(".tabs button[data-tab='splits']")
    page.click("#tab-splits .seg button:has-text('£100,000')")
    n = count_text(page)
    expected = sum(1 for s in DATA["splits"] if s["threshold"] == 100000 and not s["care"])
    assert n == expected


def test_benford_toggle_switches_population(page) -> None:  # noqa: ANN001
    page.click(".tabs button[data-tab='benford']")
    assert "Nonconformity" in page.locator("#tab-benford .kpis").inner_text()
    page.click("#tab-benford button:has-text('Standard tariffs removed')")
    assert "Acceptable" in page.locator("#tab-benford .kpis").inner_text()


def test_finding_card_deep_links_with_filters(page) -> None:  # noqa: ANN001
    page.locator(".fcard", has_text="F7").locator("button").click()
    assert page.url.endswith("#duplicates")
    assert page.locator("#f-sup").input_value() == "ALCEDO"
    assert count_text(page) == sum(1 for g in DATA["exact"] if "ALCEDO" in g["supplier"])


def test_back_button_returns_to_previous_tab(page) -> None:  # noqa: ANN001
    page.click(".tabs button[data-tab='benford']")
    page.click(".tabs button[data-tab='calendar']")
    page.go_back()
    page.wait_for_function("location.hash === '#benford'")
    assert page.locator("#tab-benford").is_visible()


def test_error_state_offers_retry(browser, base_url) -> None:  # noqa: ANN001
    ctx = browser.new_context(bypass_csp=True)
    pg = ctx.new_page()
    pg.route("**/data/dashboard.json", lambda r: r.fulfill(status=404, body="missing"))
    pg.goto(base_url)
    pg.wait_for_selector("#status.error")
    assert pg.locator("#status button", has_text="Retry").is_visible()
    ctx.close()


def test_mobile_layout_has_no_horizontal_overflow(browser, base_url) -> None:  # noqa: ANN001
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, is_mobile=True,
                              bypass_csp=True)
    pg = ctx.new_page()
    for tab in ["overview", "duplicates", "benford", "about"]:
        pg.goto(f"{base_url}#{tab}")
        pg.wait_for_selector(f"#tab-{tab}:not([hidden]) .card, #tab-{tab}:not([hidden]) .hero")
        overflow = pg.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        assert overflow <= 1, (tab, overflow)
    ctx.close()
