import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(3500)

    def probe(label):
        info = page.evaluate("""() => {
          const cs = document.querySelectorAll('canvas');
          return [...cs].map(c => ({
            cw: c.clientWidth, ch: c.clientHeight,
            bw: c.width, bh: c.height,
            op: getComputedStyle(c).opacity,
            cls: (c.className || '').slice(0, 40),
          }));
        }""")
        y = page.evaluate("window.scrollY")
        print(label, "scrollY=", y, "canvases=", info)

    probe("top")
    page.evaluate("window.scrollTo(0, 600)")
    page.wait_for_timeout(1500)
    probe("at600")
    page.evaluate("window.scrollTo(0, 1400)")
    page.wait_for_timeout(1500)
    probe("at1400")
    print("errors:", rec.page_errors)
finally:
    browser.close()
    pw.stop()
