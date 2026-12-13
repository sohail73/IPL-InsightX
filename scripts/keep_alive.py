"""
scripts/keep_alive.py  -  keep the free-tier deployments awake
==============================================================
Run by the GitHub Actions workflow .github/workflows/keep-alive.yml (every 6 hours), or by hand:

    STREAMLIT_APP_URL=https://your-app.streamlit.app API_URL=https://your-api.onrender.com python scripts/keep_alive.py

* Streamlit Community Cloud puts an app to sleep after 12 hours without a visit, and a plain HTTP request is not
  a visit. So this script opens the app in a real (headless) browser, clicks "Yes, get this app back up!"
  if the sleep page is shown, and waits until the app is rendered.
* The API (free Render service) is called on /health and /status. /status also touches the database,
  which wakes a scale-to-zero PostgreSQL such as Neon.

Exit code 1 means something did not come back, so the failed workflow run sends you an e-mail.
Needs:  pip install playwright && playwright install chromium
"""
from __future__ import annotations

import os
import re
import sys
import time
import urllib.request

APP_URL = os.environ.get("STREAMLIT_APP_URL", "").strip()
API_URL = os.environ.get("API_URL", "").strip().rstrip("/")
READY_TEXT = os.environ.get("READY_TEXT", "Everything in one platform")     # text only the running Home page shows
WAKE_BUTTON = re.compile(r"get this app back up", re.I)


def log(message: str) -> None:
    print(f"[keep-alive] {message}", flush=True)


def visit_app(url: str, timeout_s: int = 300) -> bool:
    """Open the app like a visitor. Wake it up when it is asleep. True when the app is rendered."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto(url, wait_until="domcontentloaded", timeout=90_000)
            clicked = False
            deadline = time.time() + timeout_s
            while time.time() < deadline:
                for frame in page.frames:                 # on Community Cloud the app can live inside an iframe
                    try:
                        if frame.get_by_text(READY_TEXT).count():
                            log("app is awake and rendered" + (" (woken up by this run)" if clicked else ""))
                            return True
                        button = frame.get_by_role("button", name=WAKE_BUTTON)
                        if button.count():
                            log("app was asleep: clicking the wake-up button")
                            button.first.click()
                            clicked = True
                    except Exception:
                        pass                              # the frame may navigate while we look at it
                page.wait_for_timeout(3000)
            log(f"timed out after {timeout_s}s waiting for the app")
            return False
        finally:
            browser.close()


def ping_api(base: str, timeout_s: int = 120) -> bool:
    """Call /health (wakes the service) and /status (also touches the database)."""
    for path in ("/health", "/status"):
        url = base + path
        started = time.time()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "ipl-insightx-keep-alive"})
            with urllib.request.urlopen(request, timeout=timeout_s) as response:
                status = response.status
        except Exception as exc:
            log(f"{url} failed: {exc}")
            return False
        log(f"{url} -> HTTP {status} in {time.time() - started:.1f}s")
        if status != 200:
            return False
    return True


def main() -> int:
    if not APP_URL and not API_URL:
        log("Set STREAMLIT_APP_URL and/or API_URL (GitHub: Settings > Secrets and variables > Actions > Variables).")
        return 1
    results = []
    if API_URL:
        results.append(ping_api(API_URL))          # first: the API, so it is awake when the app is opened
    if APP_URL:
        results.append(visit_app(APP_URL))
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
