"""Capture dashboard screenshots: python scripts/screenshots.py [base_url]  (serve the repo root first)."""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
TABS = ["overview", "activation", "retention", "channels", "experiment", "planner"]
CHROME = "/usr/bin/google-chrome"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        kw = {"executable_path": CHROME} if Path(CHROME).exists() else {}
        browser = p.chromium.launch(**kw)
        page = browser.new_page(viewport={"width": 1366, "height": 900}, device_scale_factor=1)
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        for i, tab in enumerate(TABS, 1):
            page.goto(f"{BASE}/dashboard/#{tab}")
            page.wait_for_selector(f"#tab-{tab} .card")
            page.wait_for_timeout(900)  # let chart animations finish
            page.screenshot(path=str(OUT / f"{i}_{tab}.png"), full_page=True)
            print("saved", tab)
        mobile = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
        mobile.goto(f"{BASE}/dashboard/#overview")
        mobile.wait_for_selector("#tab-overview .card")
        mobile.wait_for_timeout(900)
        mobile.screenshot(path=str(OUT / "mobile_overview.png"))
        browser.close()
        if errors:
            raise SystemExit("Browser errors: " + "; ".join(errors))


if __name__ == "__main__":
    main()
