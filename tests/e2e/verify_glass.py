"""Screenshots: landing unchanged; interior glass (overview, synthlm, sidebar)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="networkidle")
    page.wait_for_timeout(1600)
    shot(page, "glass-01-landing")

    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_timeout(900)
    page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1800)
    shot(page, "glass-02-overview")

    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_selector("#synthlm-title", timeout=30000)
    page.wait_for_timeout(1800)
    shot(page, "glass-03-synthlm")

    page.screenshot(path=str(Path(__file__).parent / "artifacts" / "glass-04-sidebar.png"),
                    clip={"x": 0, "y": 0, "width": 320, "height": 520})
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
finally:
    browser.close()
    pw.stop()
