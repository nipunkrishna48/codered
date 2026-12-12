"""Screenshots: deep COBOL questions in the SynthLM UI (webbol flow + wheelchair trap)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import BASE_URL, Recorder, launch, shot

rec = Recorder()
pw, browser, context, page = launch(rec, width=1440, height=950)


def open_project(page, name_fragment):
    page.goto(BASE_URL, wait_until="networkidle")
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_selector("#recent-projects-title", timeout=20000)
    page.wait_for_timeout(800)
    page.locator("button", has_text=name_fragment).first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1200)
    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_selector("#synthlm-title", timeout=30000)
    page.wait_for_timeout(1500)


def ask(page, question, timeout_s=300):
    prev = page.locator("article").count()
    inp = page.locator('input[aria-label="Ask SynthLM a question"]')
    inp.fill(question)
    page.locator("form").get_by_role("button", name="Ask").click()
    page.wait_for_function(
        """(prev) => {
             const stop = [...document.querySelectorAll('button')].filter(b => b.innerText.trim() === 'Stop');
             if (stop.length) return false;
             const arts = document.querySelectorAll('article');
             if (arts.length <= prev) return false;
             const txt = (arts[arts.length-1].innerText || '').trim();
             return txt.length > 100 && !txt.includes('Retrieving evidence');
           }""",
        arg=prev, timeout=timeout_s * 1000)
    page.wait_for_timeout(600)
    page.locator("article").last.scroll_into_view_if_needed()
    page.wait_for_timeout(400)


try:
    open_project(page, "jmsdnns/webbol")
    ask(page, "Walk through a full request lifecycle in webbol: from WEBSERVER.ACcept-Loop accepting a socket connection to the HTTP response being sent. Name each paragraph involved with citations.")
    shot(page, "deep-01-webbol-flow")

    open_project(page, "azac/cobol-on-wheelchair")
    ask(page, "Where in this codebase are the personas and reactions database tables created?")
    shot(page, "deep-02-wheelchair-trap")
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
finally:
    browser.close()
    pw.stop()
