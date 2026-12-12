"""Focused verification after the tab-persistence fix."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.sync_api import Page  # noqa: E402

from harness import BASE_URL, Recorder, launch, shot  # noqa: E402

RESULTS: list[tuple[str, str, str]] = []


def record(name: str, ok: bool, evidence: str) -> None:
    RESULTS.append((name, "PASS" if ok else "FAIL", evidence))
    print(f"\n### {name} -> {'PASS' if ok else 'FAIL'}\n    {evidence}")


def open_synthlm(page: Page) -> None:
    page.goto(BASE_URL, wait_until="networkidle")
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_selector("#recent-projects-title", timeout=20000)
    page.wait_for_timeout(800)
    page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1200)
    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_selector("#synthlm-title", timeout=40000)
    page.wait_for_timeout(1500)


def ask(page: Page, question: str, timeout_s: int = 240) -> str:
    prev = page.locator("article").count()
    inp = page.locator('input[aria-label="Ask SynthLM a question"]')
    inp.fill(question)
    page.locator("form").get_by_role("button", name="Ask").click()
    page.wait_for_function(
        """(prev) => {
             const stop = [...document.querySelectorAll('button')]
               .filter(b => b.innerText.trim() === 'Stop');
             if (stop.length) return false;
             const arts = document.querySelectorAll('article');
             if (arts.length <= prev) return false;
             const last = arts[arts.length - 1];
             const txt = (last.innerText || '').trim();
             if (last.querySelector('[role="alert"]')) return true;
             return txt.length > 120 && !txt.includes('Retrieving evidence');
           }""",
        arg=prev,
        timeout=timeout_s * 1000,
    )
    page.wait_for_timeout(400)
    return page.locator("article").last.inner_text()


rec = Recorder()
pw, browser, context, page = launch(rec)
try:
    open_synthlm(page)

    # 1 deterministic
    text = ask(page, "How do I run it locally?")
    record("deterministic answer", "0-token route" in text.lower(), text[:200])

    # 2 model answer with citations
    text = ask(page, "where is the ledger persistence code?")
    lc = text.lower()
    record(
        "model answer grounded",
        "ground" in lc and "ledger" in lc,
        text[:260],
    )
    chips = page.locator("article").last.locator("button").filter(
        has_text="ledger_store.py"
    )
    chip_count = chips.count()
    record("citation chip present", chip_count > 0, f"chips={chip_count}")
    shot(page, "fix-01-model-answer")

    # 3 click citation -> source explorer
    if chip_count:
        chips.first.click()
        page.wait_for_timeout(2500)
        body = page.locator("body").inner_text()
        opened = "ledger_store.py" in body and (
            "SOURCE EXPLORER" in body.upper() or "SOURCE" in body.upper()
        )
        record("citation opens source explorer", opened, f"source markers={opened}")
        shot(page, "fix-02-source-explorer")

    # 4 back to synthlm -> conversation survives (the fix)
    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_selector("#synthlm-title", timeout=20000)
    page.wait_for_timeout(1200)
    arts = page.locator("article").count()
    body_lc = page.locator("body").inner_text().lower()
    survived = arts >= 2 and "run it locally" in body_lc
    record("conversation survives tab switch", survived, f"articles={arts}")

    # 5 Auto mode
    page.get_by_role("button", name="Auto", exact=True).first.click()
    text = ask(page, "how does the API authenticate requests and where is that enforced?", 300)
    lc = text.lower()
    record(
        "auto mode completes",
        ("ground" in lc or "connect" in lc or "configuration" in lc) and len(text) > 60,
        text[:300],
    )
    shot(page, "fix-03-auto")

    # 6 Repository tab
    page.get_by_role("button", name="Repository", exact=True).first.click()
    page.wait_for_timeout(2500)
    body = page.locator("body").inner_text()
    record(
        "repository tab panels",
        "Runbook" in body and "Languages" in body and "Indexed files" in body,
        "panels present",
    )
    shot(page, "fix-04-repository")

    # 7 Connect tab
    page.get_by_role("button", name="Connect LLM", exact=True).first.click()
    page.wait_for_timeout(2500)
    body = page.locator("body").inner_text()
    record(
        "connect tab models and config",
        "qwen2.5-coder" in body or "Current connection" in body,
        body[:200],
    )
    page.get_by_role("button", name="Discover models", exact=True).first.click()
    page.wait_for_timeout(4000)
    record(
        "discover models",
        "qwen2.5-coder" in page.locator("body").inner_text(),
        "ollama tags listed",
    )
    shot(page, "fix-05-connect")

    # 8 Model tab
    page.get_by_role("button", name="Model", exact=True).first.click()
    page.wait_for_timeout(2000)
    body = page.locator("body").inner_text()
    record(
        "model tab eval card",
        "Held-out evaluation" in body and "Path accuracy" in body,
        body[:200],
    )

    # 9 1024px overflow
    page.set_viewport_size({"width": 1024, "height": 900})
    page.wait_for_timeout(800)
    overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    record("no horizontal overflow at 1024", overflow <= 0, f"overflow={overflow}px")
    shot(page, "fix-06-1024")
finally:
    rec.dump("fix")
    print("\nconsole errors:", [c for c in rec.console if "error" in c.lower()])
    print("page errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
    print("failed requests:", rec.failed_requests)
    print("\nSUMMARY")
    for name, status, _ in RESULTS:
        print(f"  {status:4} {name}")
    browser.close()
    pw.stop()
