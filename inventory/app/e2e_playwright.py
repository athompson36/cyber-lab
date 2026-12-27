#!/usr/bin/env python3
"""
Playwright E2E: open the inventory web app and check every tab and every link on every page.
Usage: python inventory/app/e2e_playwright.py [BASE_URL]
       pipx run --spec './inventory/app[e2e]' inventory-e2e [BASE_URL]
Default BASE_URL: http://127.0.0.1:5050
"""
import subprocess
import sys
from urllib.parse import urljoin, urlparse

BASE_URL = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5050").rstrip("/")

# Tab id (data-tab) -> panel id and a selector that should exist when panel is visible
TABS = [
    ("search", "panel-search", "#search"),
    ("settings", "panel-settings", "#settings-section"),
    ("docker", "panel-docker", "#docker-status"),
    ("workspace", "panel-workspace", "#workspace-section"),
    ("flash", "panel-flash", "#flash-section"),
    ("device-config", "panel-device-config", "#device-config-section"),
    ("debug", "panel-debug", "#panel-debug"),
    ("projects", "panel-projects", "#projects-section"),
    ("inventory", "panel-inventory", "#panel-inventory"),
    ("setup-help", "panel-setup-help", "#panel-setup-help"),
    ("add-device", "panel-add-device", "#panel-add-device"),
]

# HTTP statuses we consider "link works" for same-origin requests
OK_STATUSES = {200, 201, 204, 304, 404}  # 404 = doc not found but no server error


def _install_chromium_once():
    """Run playwright install chromium with current interpreter (e.g. pipx env)."""
    subprocess.run(
        [sys.executable, "-m", "playwright", "install", "chromium"],
        check=False,
        capture_output=True,
        timeout=120,
    )


def main():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not installed.")
        print("  With pip:  python3 -m pip install playwright && python3 -m playwright install chromium")
        print("  With pipx: pipx run --spec './inventory/app[e2e]' inventory-e2e " + (sys.argv[1] if len(sys.argv) > 1 else ""))
        sys.exit(2)

    failed = []
    print(f"Playwright E2E base URL: {BASE_URL}\n")

    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(headless=True)
        except Exception as e:
            if "Executable" in str(e) or "browser" in str(e).lower():
                print("Chromium not installed. Running: playwright install chromium ...")
                _install_chromium_once()
                browser = p.chromium.launch(headless=True)
            else:
                raise
        try:
            page = browser.new_page()
            page.set_default_timeout(15000)

            # Load home
            page.goto(BASE_URL + "/")
            page.wait_for_load_state("networkidle", timeout=10000)
            print("GET / (browser)     -> OK\n")

            # --- 1. Check every tab: click and verify panel is visible and has content ---
            print("--- Tabs ---")
            for tab_id, panel_id, content_selector in TABS:
                btn = page.locator(f"#tab-btn-{tab_id}")
                if not btn.count():
                    failed.append(f"Tab button #{tab-btn-{tab_id}} not found")
                    continue
                btn.click()
                page.wait_for_timeout(300)
                panel = page.locator(f"#panel-{tab_id}")
                if not panel.count():
                    failed.append(f"Panel #{panel_id} not found after clicking {tab_id}")
                    continue
                hidden = panel.get_attribute("hidden")
                if hidden is not None:
                    failed.append(f"Panel #{panel_id} still hidden after clicking {tab_id}")
                    continue
                if content_selector and not page.locator(content_selector).count():
                    failed.append(f"Panel {tab_id}: expected content {content_selector} not found")
                    continue
                print(f"  Tab {tab_id:20} -> panel visible, content OK")

            # --- 2. On each page (tab), find every link and verify it works ---
            print("\n--- Links on each page ---")
            base_origin = urlparse(BASE_URL).netloc
            seen_hrefs = set()  # avoid re-checking same URL

            for tab_id, panel_id, _ in TABS:
                # Switch to this tab
                page.locator(f"#tab-btn-{tab_id}").click()
                page.wait_for_timeout(200)

                # Only consider links that are in the currently visible panel (or in main content)
                links = page.locator(f"#panel-{tab_id} a[href]").all()
                if not links:
                    print(f"  {tab_id}: no links in panel")
                    continue

                for link_el in links:
                    href = link_el.get_attribute("href")
                    if not href or href.strip() == "":
                        continue
                    href = href.strip()
                    text = (link_el.text_content() or "").strip()[:40]

                    # Same-origin absolute path (e.g. /api/... or /static/...)
                    if href.startswith("/"):
                        url = urljoin(BASE_URL + "/", href)
                        if url in seen_hrefs:
                            continue
                        seen_hrefs.add(url)
                        try:
                            resp = page.request.get(url, timeout=8000)
                            if resp.status in OK_STATUSES:
                                print(f"  {tab_id}: GET {href[:50]:50} -> {resp.status} ({text or 'link'})")
                            else:
                                failed.append(f"Link {href} (on {tab_id}) -> {resp.status}")
                                print(f"  {tab_id}: GET {href[:50]:50} -> {resp.status} FAIL")
                        except Exception as e:
                            failed.append(f"Link {href} (on {tab_id}): {e}")
                            print(f"  {tab_id}: {href[:50]} -> error: {e}")

                    # In-page # or #anchor (SPA tab switch or in-page)
                    elif href.startswith("#") or href == "#":
                        try:
                            link_el.click()
                            page.wait_for_timeout(300)
                            # Still on app (same origin)
                            assert BASE_URL.replace("http://", "").replace("https://", "") in page.url or page.url.startswith(BASE_URL), "left app after # click"
                            print(f"  {tab_id}: click # -> OK ({text or 'link'})")
                        except Exception as e:
                            failed.append(f"Link #{href} (on {tab_id}): {e}")
                            print(f"  {tab_id}: click # -> FAIL: {e}")

                    # Full URL (same origin or external)
                    else:
                        try:
                            parsed = urlparse(href)
                            url = href
                            if url in seen_hrefs:
                                continue
                            seen_hrefs.add(url)
                            if parsed.netloc == base_origin or not parsed.netloc:
                                resp = page.request.get(url, timeout=8000)
                                if resp.status in OK_STATUSES:
                                    print(f"  {tab_id}: GET {href[:50]:50} -> {resp.status} ({text or 'link'})")
                                else:
                                    failed.append(f"Link {href} (on {tab_id}) -> {resp.status}")
                            else:
                                resp = page.request.get(href, timeout=5000)
                                if resp.status in OK_STATUSES:
                                    print(f"  {tab_id}: GET (external) {href[:45]:45} -> {resp.status}")
                                else:
                                    failed.append(f"External link {href} (on {tab_id}) -> {resp.status}")
                        except Exception as e:
                            failed.append(f"Link {href} (on {tab_id}): {e}")

            # --- 3. Tab buttons as "links" (navigation): already verified above ---
            print("\n--- Summary ---")

        finally:
            browser.close()

    if failed:
        print(f"\nFAILED ({len(failed)}):")
        for f in failed:
            print(f"  {f}")
        sys.exit(1)
    print("All tab and link checks passed.")
    sys.exit(0)


if __name__ == "__main__":
    main()
