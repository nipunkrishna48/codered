import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="networkidle")
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_selector("#recent-projects-title", timeout=20000)
    page.wait_for_timeout(800)
    page.locator("button", has_text="jmsdnns/webbol").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1500)
    shot(page, "cobol-01-overview")
    page.locator("button", has_text="Architecture").first.click()
    page.wait_for_timeout(3500)
    shot(page, "cobol-02-architecture")
    page.locator("button", has_text="Call Graph").first.click()
    page.wait_for_timeout(3000)
    shot(page, "cobol-03-callgraph")
    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_selector("#synthlm-title", timeout=30000)
    page.wait_for_timeout(2000)
    shot(page, "cobol-04-synthlm")
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
finally:
    browser.close()
    pw.stop()
