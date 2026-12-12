"""E2E: SynthLM Ask view — acceptance criteria 1, 2, 3, 4 + tab persistence.

Run:  PYTHONIOENCODING=utf-8 python tests/e2e/test_ask.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.sync_api import Page  # noqa: E402

from harness import ARTIFACTS, BASE_URL, Recorder, launch, shot  # noqa: E402

RESULTS: list[tuple[str, str, str]] = []


def record(criterion: str, status: str, evidence: str) -> None:
    RESULTS.append((criterion, status, evidence))
    print(f"\n### {criterion} -> {status}\n    {evidence}")


def open_synthlm(page: Page) -> None:
    page.goto(BASE_URL, wait_until="networkidle")
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_selector("#recent-projects-title", timeout=15000)
    page.wait_for_timeout(800)
    # first completed project card in "Recent repositories"
    cards = page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)")
    print(f"recent cards found: {cards.count()}")
    cards.first.click()
    page.wait_for_selector("text=WORKSPACE / OVERVIEW", timeout=30000)
    page.wait_for_timeout(1500)
    shot(page, "10-dashboard")

    sidebar = page.locator("button", has_text="Local SLM analyst").first
    sidebar.click()
    page.wait_for_selector("#synthlm-title", timeout=30000)
    page.wait_for_timeout(1500)


def article_count(page: Page) -> int:
    return page.locator("article").count()


def wait_turn(page: Page, prev: int, timeout_s: int = 240) -> str:
    """Wait until the newest answer card is finished (no Stop button)."""
    page.wait_for_function(
        """(prev) => {
             const stopBtns = [...document.querySelectorAll('button')]
               .filter(b => b.innerText.trim() === 'Stop');
             if (stopBtns.length) return false;
             const arts = document.querySelectorAll('article');
             if (arts.length <= prev) return false;
             const last = arts[arts.length - 1];
             const txt = (last.innerText || '').trim();
             if (last.querySelector('[role="alert"]')) return true;
             return txt.length > 80 && !txt.includes('Retrieving evidence');
           }""",
        arg=prev,
        timeout=timeout_s * 1000,
    )
    return page.locator("article").last.inner_text()


def synthlm_body(page: Page) -> str:
    return page.locator("#synthlm-title").locator("xpath=ancestor::section[1]").inner_text()


rec = Recorder()
pw, browser, context, page = launch(rec)

try:
    open_synthlm(page)

    # ---------------- Criterion 1 ----------------
    body = page.locator("body").inner_text()
    header_section = page.locator("section").filter(has=page.locator("#synthlm-title")).first
    header_text = header_section.inner_text()
    header_lc = header_text.lower()
    checks = {
        "title SynthLM": bool(re.search(r"^SynthLM$", header_text, re.M)),
        "indexed pill": bool(re.search(r"indexed · [\d,]+ files", header_lc)),
        "ollama pill": ("ollama online" in header_lc) or ("ollama offline" in header_lc),
        "stats Files": page.get_by_text("Files", exact=True).count() > 0,
        "stats Symbols": page.get_by_text("Symbols", exact=True).count() > 0,
        "stats Call edges": page.get_by_text("Call edges", exact=True).count() > 0,
        "stats Lines": page.get_by_text("Lines", exact=True).count() > 0,
        "stats Indexed tokens": page.get_by_text("Indexed tokens", exact=True).count() > 0,
        "stats Source": page.get_by_text("Source", exact=True).count() > 0,
        "question input": page.locator('input[aria-label="Ask SynthLM a question"]').count() > 0,
        "no error banner": header_section.locator('[role="alert"]').count() == 0,
    }
    input_enabled = page.locator('input[aria-label="Ask SynthLM a question"]').is_enabled()
    checks["input enabled"] = input_enabled
    shot(page, "11-synthlm-ask")
    missing = [k for k, v in checks.items() if not v]
    record(
        "1. Ask view opens usable",
        "PASS" if not missing else "FAIL",
        f"checks={json.dumps(checks, ensure_ascii=False)}; header={header_text[:400]!r}; missing={missing}",
    )

    # ---------------- Criterion 2: deterministic route ----------------
    before = article_count(page)
    starter = page.get_by_role("button", name="How do I run it locally?")
    starter_visible = starter.count() > 0
    if starter_visible:
        starter.first.click()
    else:
        inp = page.locator('input[aria-label="Ask SynthLM a question"]')
        inp.fill("How do I run it locally?")
        page.locator("form").get_by_role("button", name="Ask").click()
    text2 = wait_turn(page, before)
    page.wait_for_timeout(500)
    shot(page, "12-direct-deterministic")
    has_intent = bool(
        re.search(r"\n[A-Z][A-Z_]{2,}\n", text2) or re.search(r"\b(intent|route|intent)", text2, re.I)
    )
    # intent is rendered as an uppercase mono span before the mode pill
    intent_el = page.locator("article").last.locator("span.font-mono.uppercase").first
    intent_text = ""
    if intent_el.count() > 0:
        try:
            intent_text = intent_el.inner_text(timeout=1000)
        except Exception:
            intent_text = ""
    zero_pill = page.locator("article").last.get_by_text("0-token route").count() > 0
    unverified = page.locator("article").last.get_by_text("Unverified").count() > 0
    c2_ok = len(text2) > 40 and bool(intent_text.strip()) and zero_pill and not unverified
    record(
        "2. Direct deterministic route",
        "PASS" if c2_ok else "FAIL",
        f"answer_len={len(text2)}, intent={intent_text!r}, 0-token pill={zero_pill}, "
        f"unverified={unverified}, starter_button={starter_visible}; answer={text2[:500]!r}",
    )

    # ---------------- Criterion 3: direct model route ----------------
    before = article_count(page)
    inp = page.locator('input[aria-label="Ask SynthLM a question"]')
    inp.fill("where is the ledger persistence code?")
    page.locator("form").get_by_role("button", name="Ask").click()
    text3 = wait_turn(page, before)
    page.wait_for_timeout(500)
    shot(page, "13-direct-model-answer")
    last = page.locator("article").last
    answer_text = last.inner_text()
    mentions_path = bool(re.search(r"[\w./-]+\.(py|ts|tsx|js|java|md|json|txt)\b", answer_text))
    grounded = last.get_by_text("Grounded").count() > 0
    unverified = last.get_by_text("Unverified").count() > 0

    # verified citation chips live under the "Verified citations" kicker
    cite_section = last.locator("div", has_text=re.compile(r"^Verified citations$"))
    chip = None
    chip_label = ""
    if cite_section.count() > 0:
        buttons = cite_section.first.locator("button")
        for i in range(buttons.count()):
            t = buttons.nth(i).inner_text().strip()
            if re.search(r"[\w./-]+:\d+", t):
                chip = buttons.nth(i)
                chip_label = t
                break
    chip_ok = chip is not None
    record(
        "3a. Direct model answer grounded with citations",
        "PASS" if (mentions_path and grounded and chip_ok and not unverified) else "FAIL",
        f"mentions_path={mentions_path}, grounded={grounded}, unverified={unverified}, "
        f"chip={chip_label!r}; answer={answer_text[:700]!r}",
    )

    # open Source Explorer via the citation chip
    opened_file = ""
    line_evidence = ""
    if chip is not None:
        chip.click()
        page.wait_for_timeout(2500)
        shot(page, "14-source-explorer-from-citation")
        explorer_header = ""
        hdr = page.locator("span.font-mono").filter(has_text=re.compile(r"\.(py|ts|tsx|js|md)$"))
        # file header span in Source Explorer
        try:
            explorer_header = page.locator("text=lines").first.inner_text(timeout=3000)
        except Exception:
            explorer_header = ""
        body_explorer = page.locator("body").inner_text()
        # identify opened file from the editor header (path + "language • N lines")
        m = re.search(r"([\w./-]+\.(py|ts|tsx|js|md))\s*\n?\s*\w+\s*•\s*\d+\s*lines", body_explorer)
        opened_file = m.group(1) if m else ""
        # Monaco whole-line highlight for the target line
        line_evidence = page.evaluate(
            """() => {
                 const lines = [...document.querySelectorAll('.monaco-editor .view-lines .view-line')];
                 const hits = lines
                   .map(l => ({txt: l.innerText.slice(0, 80),
                               bg: getComputedStyle(l).backgroundColor}))
                   .filter(h => h.bg && h.bg !== 'rgba(0, 0, 0, 0)' && h.bg !== 'transparent');
                 return JSON.stringify(hits.slice(0, 3));
               }"""
        )
    target_line = ""
    m2 = re.search(r":(\d+)", chip_label)
    if m2:
        target_line = m2.group(1)
    file_ok = bool(opened_file) and (opened_file in chip_label or chip_label.startswith(opened_file))
    record(
        "3b. Citation chip opens Source Explorer",
        "PASS" if (chip_ok and file_ok) else "FAIL",
        f"chip={chip_label!r}, opened_file={opened_file!r}, target_line={target_line}, "
        f"monaco_highlight={line_evidence}",
    )

    # return to SynthLM and check conversation survived
    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_selector("#synthlm-title", timeout=15000)
    page.wait_for_timeout(1500)
    kept_articles = article_count(page)
    kept_text = page.locator("body").inner_text()
    persisted = "How do I run it locally?" in kept_text and "ledger persistence" in kept_text
    shot(page, "15-back-to-synthlm-conversation-persisted")
    record(
        "3c. Conversation persists after visiting Source Explorer",
        "PASS" if persisted else "FAIL",
        f"articles={kept_articles} (expected >=3), persisted={persisted}",
    )

    # ---------------- Criterion 4: pipeline trace ----------------
    trace_summaries = page.locator("summary", has_text=re.compile(r"Pipeline trace · \d+ step\(s\)"))
    trace_present = trace_summaries.count() > 0
    trace_label = trace_summaries.first.inner_text().strip() if trace_present else ""
    steps = 0
    if trace_present:
        trace_summaries.first.click()
        page.wait_for_timeout(400)
        steps = page.locator("details[open] ol li").count()
    shot(page, "16-pipeline-trace-expanded")
    record(
        "4. Pipeline trace toggle + steps",
        "PASS" if (trace_present and steps >= 1) else "FAIL",
        f"label={trace_label!r}, steps_visible={trace_present and steps >= 1}, step_count={steps}",
    )

    # ---------------- tab switching back and forth ----------------
    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_timeout(600)
    for label in ("Overview", "Source Explorer"):
        page.locator("button", has_text=label).first.click()
        page.wait_for_timeout(900)
    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_timeout(1200)
    still_there = page.locator("#synthlm-title").count() > 0 and article_count(page) >= 3
    shot(page, "17-after-tab-hopping")
    record(
        "App healthy after tab hopping",
        "PASS" if still_there else "FAIL",
        f"synthlm_title={page.locator('#synthlm-title').count()}, articles={article_count(page)}",
    )
except Exception as exc:  # noqa: BLE001
    import traceback

    traceback.print_exc()
    shot(page, "99-failure")
    record("HARNESS", "ERROR", f"{type(exc).__name__}: {exc}")

# console / network
rec.dump("ask")
console_new = rec.console
bad = rec.bad_responses
print("\n\n===== CONSOLE =====")
for line in console_new:
    print(" ", line[:400])
print("\n===== FAILED REQUESTS =====")
for r in rec.failed_requests:
    print(" ", r)
print("\n===== 4xx/5xx =====")
for r in bad:
    print(" ", r)

print("\n\n===== RESULTS =====")
for c, s, e in RESULTS:
    print(f"{s} | {c} | {e[:300]}")

context.close()
browser.close()
pw.stop()
