import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(2600)
    page.evaluate("""() => {
      const el = document.querySelector('section[aria-label^="Intro"]');
      const rect = el.getBoundingClientRect();
      const total = el.offsetHeight - window.innerHeight;
      window.scrollTo(0, window.scrollY + rect.top + total + 50);
    }""")

    def probe(label):
        info = page.evaluate("""() => ({
          y: window.scrollY,
          docH: document.documentElement.scrollHeight,
          canvases: document.querySelectorAll('canvas').length,
          sceneH: document.querySelector('section[aria-label^="Intro"]')?.offsetHeight ?? null,
          h1: document.querySelector('h1')?.textContent ?? null,
          h1rect: (() => { const r = document.querySelector('h1')?.getBoundingClientRect(); return r ? {top: r.top, left: r.left} : null; })(),
        })""")
        print(label, info)

    for wait in (700, 1200, 2000):
        page.wait_for_timeout(wait if wait == 700 else 800)
        probe(f"t+{wait}")
    shot(page, "probe-after-complete")
    print("errors:", rec.page_errors, rec.bad_responses[:3])
finally:
    browser.close()
    pw.stop()
