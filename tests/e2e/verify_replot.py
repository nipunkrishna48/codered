"""Verify: nodes appear before any edge; Replot button restarts the build-up."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)
try:
    page.goto(BASE_URL, wait_until="domcontentloaded")
    page.wait_for_timeout(1400)
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_timeout(900)
    page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1000)
    page.locator("button", has_text="Architecture").first.click()
    page.wait_for_selector(".react-flow__node", timeout=30000)
    page.wait_for_timeout(900)
    shot(page, "replot-01-boxes-first")
    page.wait_for_timeout(7000)
    shot(page, "replot-02-connected")

    n_edges_early = page.evaluate("document.querySelectorAll('.react-flow__edge').length")
    print("edges after build:", n_edges_early)

    page.get_by_role("button", name="Replot").click()
    page.wait_for_selector(".react-flow__node", timeout=30000)
    page.wait_for_timeout(900)
    shot(page, "replot-03-after-replot-click")
    edges_after_click = page.evaluate("document.querySelectorAll('.react-flow__edge').length")
    nodes_after_click = page.evaluate("document.querySelectorAll('.react-flow__node').length")
    print("after replot click edges:", edges_after_click, "nodes:", nodes_after_click)
    page.wait_for_timeout(7000)
    shot(page, "replot-04-rebuilt")
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
finally:
    browser.close()
    pw.stop()
