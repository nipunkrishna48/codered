"""After scene completion: landing hero proportions + static owl on scroll."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(2500)
    # scroll through the scene to completion
    page.evaluate("""() => {
      const el = document.querySelector('section[aria-label^="Intro"]');
      const rect = el.getBoundingClientRect();
      const total = el.offsetHeight - window.innerHeight;
      window.scrollTo(0, window.scrollY + rect.top + total + 50);
    }""")
    page.wait_for_timeout(2600)  # lerp + completion collapse
    page.wait_for_function("""() => {
      const el = document.querySelector('section[aria-label^="Intro"]');
      return !el || el.offsetHeight === 0;
    }""", timeout=30000)
    shot(page, "restore-01-hero")
    page.evaluate("window.scrollTo(0, window.scrollY + 700)")
    page.wait_for_timeout(1400)
    shot(page, "restore-02-scrolled")
    # back to very top: hero header should be there, scene must NOT replay
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(1500)
    shot(page, "restore-03-backtop")
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses[:4])
finally:
    browser.close()
    pw.stop()
