"""Staged graph build-up: capture early / mid / final states of Architecture."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(1400)
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_timeout(900)
    page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1000)
    page.locator("button", has_text="Architecture").first.click()
    page.wait_for_selector(".react-flow__node", timeout=30000)
    page.wait_for_timeout(700)
    shot(page, "build-01-early")
    page.wait_for_timeout(2800)
    shot(page, "build-02-mid")
    page.wait_for_timeout(5200)
    shot(page, "build-03-final")
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
finally:
    browser.close()
    pw.stop()
