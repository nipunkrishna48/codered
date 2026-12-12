"""Scroll the laptop scene through its stages and screenshot each."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.wait_for_selector('section[aria-label^="Intro"]', timeout=20000)
    page.wait_for_timeout(3000)  # three + textures lazy load

    def scroll_to_frac(frac):
        y = page.evaluate("""(frac) => {
          const el = document.querySelector('section[aria-label^="Intro"]');
          const rect = el.getBoundingClientRect();
          const total = el.offsetHeight - window.innerHeight;
          return window.scrollY + rect.top + frac * total;
        }""", frac)
        page.evaluate("(y) => window.scrollTo(0, y)", y)
        page.wait_for_timeout(1600)  # lerp settle

    for name, frac in [
        ("scene-01-start", 0.0),
        ("scene-02-pushin", 0.22),
        ("scene-03-screen", 0.5),
        ("scene-04-dissolve", 0.68),
        ("scene-05-flash", 0.79),
        ("scene-06-settle", 0.9),
    ]:
        scroll_to_frac(frac)
        shot(page, name)

    page.evaluate("window.scrollTo(0, document.body.scrollHeight * 0.45)")
    page.wait_for_timeout(1500)
    shot(page, "scene-07-dom-hero")
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses[:4])
finally:
    browser.close()
    pw.stop()
