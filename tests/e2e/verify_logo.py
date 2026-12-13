"""Screenshots: owl logo on landing (header + hero), upload, dashboard sidebar, footer."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="networkidle")
    page.wait_for_timeout(1800)
    shot(page, "logo-01-landing")

    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(1200)
    shot(page, "logo-02-landing-footer")

    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_timeout(1800)
    shot(page, "logo-03-upload")

    page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1500)
    shot(page, "logo-04-dashboard")
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
    # favicon check
    icon = page.evaluate("""() => { const l = document.querySelector('link[rel="icon"]'); return l ? l.getAttribute('href') : null; }""")
    print("favicon href:", icon)
finally:
    browser.close()
    pw.stop()
