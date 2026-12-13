"""Verify 'Presentation mode' rename: landing button -> dashboard name/badge."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="networkidle")
    page.wait_for_timeout(1500)
    btn = page.get_by_role("button", name="Presentation mode").first
    print("presentation buttons:", page.get_by_role("button", name="Presentation mode").count())
    print("try-demo buttons:", page.get_by_role("button", name="Try demo project").count())
    shot(page, "pres-01-landing")
    btn.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=60000)
    page.wait_for_timeout(1800)
    body = page.locator("body").inner_text()
    print("has (Presentation):", "(Presentation)" in body)
    print("has PRESENTATION MODE badge:", "presentation mode" in body.lower())
    print("has old (Demo) name:", "(Demo)" in body)
    shot(page, "pres-02-dashboard")
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
finally:
    browser.close()
    pw.stop()
