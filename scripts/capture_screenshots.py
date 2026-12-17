"""Capture the fictional sample with python scripts/capture_screenshots.py [URL]."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from playwright.sync_api import Locator, Page

IMAGES = Path(__file__).resolve().parents[1] / "docs/img"
SIZE = {"width": 1600, "height": 1000}

# Frame only the app. Leave its controls, data, charts and formatting intact.
FRAMING = """
[data-testid="stHeader"], [data-testid="stSidebarHeader"] {display:none !important}
[data-testid="stSidebarUserContent"] {padding-top:2rem !important}
[data-testid="stMainBlockContainer"] {padding:2rem 2.5rem 2rem !important}
[data-testid="stMain"] [data-testid="stVerticalBlock"] {gap:0.6rem !important}
"""


def visible_grid(page: Page) -> Locator:
    """Exclude the other Streamlit tabs, which stay mounted while hidden."""
    return page.locator('[data-testid="stDataFrame"]:visible').first


def wait_for_view(page: Page, plots: int = 0) -> None:
    """Wait for Streamlit's socket updates and the selected tab's canvas and charts."""
    page.wait_for_timeout(400)
    page.locator('[data-testid="stSpinner"]:visible, [data-stale="true"]:visible').first.wait_for(
        state="hidden"
    )
    visible_grid(page).locator("canvas:visible").first.wait_for()
    charts = page.locator('[data-testid="stPlotlyChart"]:visible')
    for index in range(plots):
        charts.nth(index).locator(".scatterlayer path.point").first.wait_for()
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(250)


def open_dashboard(page: Page, url: str) -> None:
    page.goto(url, wait_until="domcontentloaded")
    page.add_style_tag(content=FRAMING)
    page.get_by_test_id("stMetricValue").filter(has_text="A$374,367").wait_for()
    wait_for_view(page, plots=2)


def cash_option(page: Page) -> Locator:
    return page.get_by_test_id("stRadio").get_by_text("Cash", exact=True)


def capture(page: Page, url: str) -> None:
    """Save the overview, income statement and three-way cash comparison."""
    IMAGES.mkdir(parents=True, exist_ok=True)
    open_dashboard(page, url)
    main = page.get_by_test_id("stMain")

    def save(name: str) -> None:
        page.mouse.move(0, 0)
        # Keep the full table in frame, scrolling only as far as needed.
        main.evaluate("el => el.scrollTop = 0")
        bottom = visible_grid(page).evaluate("el => el.getBoundingClientRect().bottom")
        if name == "scenarios":
            main.evaluate("""el => {
                el.scrollTop = el.querySelector('[data-testid="stTabs"]').getBoundingClientRect().top - 25;
            }""")
        elif bottom > SIZE["height"] - 15:
            main.evaluate("(el, y) => el.scrollTop = y", bottom - SIZE["height"] + 15)
        page.wait_for_timeout(350)
        path = IMAGES / f"{name}.png"
        page.screenshot(path=path, animations="disabled")
        print(path)

    save("dashboard")
    main.get_by_role("tab", name="Income statement").click()
    wait_for_view(page)
    save("detail")
    main.get_by_role("tab", name="Scenarios").click()
    cash_option(page).click()
    wait_for_view(page, plots=1)
    save("scenarios")


def main() -> None:
    from playwright.sync_api import sync_playwright

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", help="Running Streamlit URL")
    parser.add_argument("--url", dest="app_url", help="Alternative to the positional URL")
    args = parser.parse_args()
    with sync_playwright() as api:
        browser = api.chromium.launch()
        try:
            page = browser.new_page(viewport=SIZE, device_scale_factor=1)
            capture(page, args.app_url or args.url or "http://localhost:8501")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
