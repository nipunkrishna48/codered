"""Screenshots: landing fixed background owl (top + scrolled), boxless dashboard logo."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="networkidle")
    page.wait_for_timeout(1800)
    shot(page, "owlbg-01-top")

    page.evaluate("window.scrollTo(0, 1400)")
    page.wait_for_timeout(1200)
    shot(page, "owlbg-02-scrolled")

    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(1000)
    shot(page, "owlbg-03-bottom")

    page.goto(BASE_URL, wait_until="networkidle")
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_timeout(1200)
    page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1500)
    # clip to sidebar logo area
    page.screenshot(path=str(Path(__file__).parent / "artifacts" / "owlbg-04-sidebar-logo.png"),
                    clip={"x": 0, "y": 0, "width": 320, "height": 120})
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
finally:
    browser.close()
    pw.stop()
