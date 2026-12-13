"""Screenshot landing capabilities + method sections with extracted gold icons."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(2200)
    # capabilities section
    page.locator("#capabilities").scroll_into_view_if_needed()
    page.wait_for_timeout(1200)
    shot(page, "icons-01-capabilities")
    # method steps
    page.locator("#method").scroll_into_view_if_needed()
    page.wait_for_timeout(1200)
    shot(page, "icons-02-method")
    broken = page.evaluate("""() => [...document.images]
      .filter(i => i.complete && i.naturalWidth === 0)
      .map(i => i.getAttribute('src'))""")
    print("broken images:", broken)
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
finally:
    browser.close()
    pw.stop()
