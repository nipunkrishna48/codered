"""E2E: AI Tutor removal, single Connected mode, Model tab numbers.

Run:  PYTHONIOENCODING=utf-8 python tests/e2e/verify_connected.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.sync_api import Page  # noqa: E402

from harness import BASE_URL, Recorder, launch, shot  # noqa: E402

RESULTS: list[tuple[str, str, str]] = []


def record(name: str, ok: bool, evidence: str) -> None:
    RESULTS.append((name, "PASS" if ok else "FAIL", evidence))
    print(f"\n### {name} -> {'PASS' if ok else 'FAIL'}\n    {evidence}")


def wait_turn(page: Page, prev: int, timeout_s: int = 300) -> str:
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


def open_dashboard(page: Page) -> str:
    page.goto(BASE_URL, wait_until="networkidle")
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_selector("#recent-projects-title", timeout=20000)
    page.wait_for_timeout(800)
    page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1200)
    pid = page.evaluate("""async () => {
      const r = await fetch('/api/projects');
      const list = await r.json();
      const done = list.find(p => p.status === 'completed');
      return done ? done.id : null;
    }""")
    return pid or ""


rec = Recorder()
pw, browser, context, page = launch(rec)
try:
    pid = open_dashboard(page)

    # Configure the connected LLM before opening SynthLM (backend state).
    cfg = page.evaluate(
        """async (pid) => {
          const r = await fetch(`/api/projects/${pid}/synthlm/llm/config`, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({kind: 'ollama', base_url: 'http://127.0.0.1:11434',
                                  model: 'qwen2.5-coder:3b-instruct-q4_K_M', api_key: ''})});
          return await r.json();
        }""",
        pid,
    )
    print("llm config:", cfg.get("detail"), cfg.get("reachable"))

    # N1: no AI Tutor anywhere on the dashboard
    body = page.locator("body").inner_text()
    record(
        "N1 no AI Tutor in dashboard",
        not re.search(r"ai tutor", body, re.I),
        "sidebar/body free of tutor entries",
    )

    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_selector("#synthlm-title", timeout=30000)
    page.wait_for_timeout(1500)
    body = page.locator("body").inner_text()
    record(
        "N1 no AI Tutor in SynthLM header",
        not re.search(r"ai tutor", body, re.I),
        "no tutor button in header",
    )

    # N2: exactly Direct + Connected LLM modes
    exact = lambda name: page.get_by_role("button", name=name, exact=True).count()
    modes_ok = (
        exact("Direct") == 1
        and exact("Connected LLM") >= 1
        and exact("Auto") == 0
        and exact("Drive") == 0
    )
    record("N2 exactly Direct + Connected LLM modes", modes_ok,
           f"Direct={exact('Direct')} Connected={exact('Connected LLM')} "
           f"Auto={exact('Auto')} Drive={exact('Drive')}")
    shot(page, "conn-01-modes")

    # N4: direct deterministic starter still works
    prev = page.locator("article").count()
    page.get_by_role("button", name="How do I run it locally?").first.click()
    text = wait_turn(page, prev)
    record(
        "N4 direct deterministic route",
        "0-token route" in text.lower(),
        text[:160],
    )

    # N3: Connected mode — prompt once, watch LLM grill synthLM
    page.get_by_role("button", name="Connected LLM", exact=True).first.click()
    page.wait_for_timeout(400)
    prev = page.locator("article").count()
    inp = page.locator('input[aria-label="Ask SynthLM a question"]')
    inp.fill("how do I run this project locally?")
    page.locator("form").get_by_role("button", name="Ask").click()
    text = wait_turn(page, prev, timeout_s=420)
    lc = text.lower()
    has_ask = "llm asks synthlm" in lc
    has_cmd = ("uvicorn" in lc) or ("pip install" in lc)
    record(
        "N3 connected conversation visible with real commands",
        has_ask and has_cmd and len(text) > 200,
        f"ask_visible={has_ask} cmd={has_cmd} len={len(text)} :: {text[:220]!r}",
    )
    shot(page, "conn-02-connected-run")

    # N5: Model tab numbers
    page.get_by_role("button", name="Model", exact=True).first.click()
    page.wait_for_timeout(2500)
    body = page.locator("body").inner_text()
    bl = body.lower()
    checks = {
        "loss 1.94": "1.94" in body,
        "loss 0.32": "0.32" in body,
        "29.93M": "29.93M" in body,
        "1.73%": "1.73%" in body,
        "unseen 86.3%": "86.3%" in body,
        "symbol 94.1%": "94.1%" in body,
        "held-out": "held-out" in bl,
        "553 rows": "553" in body,
    }
    record("N5 model tab training/eval numbers", all(checks.values()), str(checks))
    shot(page, "conn-03-model")

    # N6: 1024px overflow
    page.set_viewport_size({"width": 1024, "height": 900})
    page.wait_for_timeout(800)
    overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    record("N6 no horizontal overflow at 1024", overflow <= 0, f"overflow={overflow}px")
finally:
    rec.dump("connected")
    print("\npage errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
    print("\nSUMMARY")
    for name, status, _ in RESULTS:
        print(f"  {status:4} {name}")
    browser.close()
    pw.stop()
