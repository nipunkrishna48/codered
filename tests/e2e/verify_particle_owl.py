"""Verify particle owl: visible fixed bg, stays on scroll, reacts to pointer."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

OWL_FRAG = {"x": 960, "y": 440}

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="networkidle")
    page.wait_for_timeout(2600)  # lazy chunk + first frames
    canvases = page.evaluate("""() => [...document.querySelectorAll('canvas')].map(c => ({
        w: c.width, h: c.height, cw: c.clientWidth, ch: c.clientHeight,
        opacity: getComputedStyle(c).opacity }))""")
    print("canvases:", canvases)
    shot(page, "powl-01-top")

    # Interaction: hover the owl centre — particles should scatter.
    page.mouse.move(OWL_FRAG["x"], OWL_FRAG["y"], steps=12)
    page.wait_for_timeout(450)
    shot(page, "powl-02-hover")

    page.mouse.move(300, 300, steps=8)
    page.wait_for_timeout(900)
    page.evaluate("window.scrollTo(0, 1400)")
    page.wait_for_timeout(1200)
    shot(page, "powl-03-scrolled")
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
finally:
    browser.close()
    pw.stop()
