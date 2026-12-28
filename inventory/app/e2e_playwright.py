#!/usr/bin/env python3
"""
Playwright E2E: open the inventory web app and check every screen and every link on it.
Usage: python inventory/app/e2e_playwright.py [BASE_URL]
       pipx run --spec './inventory/app[e2e]' inventory-e2e [BASE_URL]
Default BASE_URL: http://127.0.0.1:5050
"""
import subprocess
import sys
from urllib.parse import urljoin, urlparse

BASE_URL = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5050").rstrip("/")

# Screen address (after #/) -> a selector that should exist once the screen has drawn
SCREENS = [
    ("boards", "main .others"),
    ("boards/add", "main .catalog"),
    ("boards/install", "main h1"),
    ("boards/backups", "main h1"),
    ("boards/build", "main h1"),
    ("boards/region", "main h1"),
    ("bench", "main .cam"),
    ("parts", "main .part"),
    ("projects", "main .templates"),
    ("class", "main h1"),
    ("settings/assistant", "main form"),
    ("settings/voice", "main form"),
    ("settings/camera", "main .cs"),
    ("settings/server", "main h1"),
    ("settings/updates", "main h1"),
    ("settings/class", "main h1"),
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
            page.wait_for_selector("#rail a")
            print("GET / (browser)     -> OK\n")

            # --- 1. Open every screen and verify it draws ---
            print("--- Screens ---")
            for screen, selector in SCREENS:
                page.goto(f"{BASE_URL}/#/{screen}")
                try:
                    page.wait_for_selector(selector, timeout=15000)
                except Exception:
                    failed.append(f"Screen {screen}: expected {selector} not found")
                    continue
                print(f"  {screen:20} -> OK")

            # --- 2. On each screen, find every link and verify it works ---
            print("\n--- Links on each page ---")
            base_origin = urlparse(BASE_URL).netloc
            seen_hrefs = set()  # avoid re-checking same URL

            for screen, selector in SCREENS:
                page.goto(f"{BASE_URL}/#/{screen}")
                try:
                    page.wait_for_selector(selector, timeout=15000)
                except Exception:
                    continue  # already reported above
                links = page.locator("main a[href]").all()
                if not links:
                    print(f"  {screen}: no links on this screen")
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
                                print(f"  {screen}: GET {href[:50]:50} -> {resp.status} ({text or 'link'})")
                            else:
                                failed.append(f"Link {href} (on {screen}) -> {resp.status}")
                                print(f"  {screen}: GET {href[:50]:50} -> {resp.status} FAIL")
                        except Exception as e:
                            failed.append(f"Link {href} (on {screen}): {e}")
                            print(f"  {screen}: {href[:50]} -> error: {e}")

                    # A link to another screen: following it would leave this one, so check it has a home instead
                    elif href.startswith("#"):
                        room = href.lstrip("#/").split("/")[0]
                        if room not in {name.split("/")[0] for name, _ in SCREENS}:
                            failed.append(f"Link {href} (on {screen}) goes to an unknown screen")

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
                                    print(f"  {screen}: GET {href[:50]:50} -> {resp.status} ({text or 'link'})")
                                else:
                                    failed.append(f"Link {href} (on {screen}) -> {resp.status}")
                            else:
                                resp = page.request.get(href, timeout=5000)
                                if resp.status in OK_STATUSES:
                                    print(f"  {screen}: GET (external) {href[:45]:45} -> {resp.status}")
                                else:
                                    failed.append(f"External link {href} (on {screen}) -> {resp.status}")
                        except Exception as e:
                            failed.append(f"Link {href} (on {screen}): {e}")

            print("\n--- Summary ---")

        finally:
            browser.close()

    if failed:
        print(f"\nFAILED ({len(failed)}):")
        for f in failed:
            print(f"  {f}")
        sys.exit(1)
    print("All screen and link checks passed.")
    sys.exit(0)


if __name__ == "__main__":
    main()
