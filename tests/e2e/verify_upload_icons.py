import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(1600)
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_timeout(1800)
    shot(page, "upload-icons-01-zip")
    page.get_by_role("tab", name="Public GitHub").click()
    page.wait_for_timeout(900)
    shot(page, "upload-icons-02-github")
    broken = page.evaluate("""() => [...document.images]
      .filter(i => i.complete && i.naturalWidth === 0).map(i => i.getAttribute('src'))""")
    print("broken:", broken)
    print("errors:", rec.page_errors, rec.bad_responses)
finally:
    browser.close()
    pw.stop()
