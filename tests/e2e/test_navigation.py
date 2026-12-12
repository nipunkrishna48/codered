"""E2E: dashboard Back/Forward navigation standard.

Run:  PYTHONIOENCODING=utf-8 python tests/e2e/test_navigation.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from playwright.sync_api import Page  # noqa: E402

from harness import BASE_URL, Recorder, launch, shot  # noqa: E402

RESULTS: list[tuple[str, str, str]] = []


def record(name: str, ok: bool, evidence: str) -> None:
    RESULTS.append((name, "PASS" if ok else "FAIL", evidence))
    print(f"\n### {name} -> {'PASS' if ok else 'FAIL'}\n    {evidence}")


def back_button(page: Page):
    return page.locator('button[aria-label^="Go back"]')


def forward_button(page: Page):
    return page.locator('button[aria-label^="Go forward"]')


def open_dashboard(page: Page) -> None:
    page.goto(BASE_URL, wait_until="networkidle")
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_selector("#recent-projects-title", timeout=20000)
    page.wait_for_timeout(800)
    page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1500)


def synthlm_visible(page: Page) -> bool:
    loc = page.locator("#synthlm-title")
    return loc.count() > 0 and loc.first.is_visible()


def goto_synthlm(page: Page) -> None:
    page.locator("button", has_text="Local SLM analyst").first.click()
    page.wait_for_selector("#synthlm-title", timeout=30000)
    page.wait_for_timeout(600)


rec = Recorder()
pw, browser, context, page = launch(rec)
try:
    # --- App-level previous screen: Landing -> Upload -> Dashboard -> Back ---
    page.goto(BASE_URL, wait_until="networkidle")
    page.get_by_role("button", name="Explore your codebase").first.click()
    page.wait_for_selector("#recent-projects-title", timeout=20000)
    page.wait_for_timeout(800)
    page.locator("button", has_text="FinPulse Payment & Ledger (Presentation)").first.click()
    page.wait_for_selector('button:has-text("Switch or import repository")', timeout=40000)
    page.wait_for_timeout(1500)

    back = back_button(page)
    label = back.get_attribute("aria-label") or ""
    record(
        "back at dashboard root exits to previous app screen",
        not synthlm_visible(page)
        and back.is_enabled()
        and "Import repository" in label,
        f"aria-label={label!r}",
    )
    back.click()
    page.wait_for_timeout(1200)
    on_upload = page.locator('button[aria-label="Back to landing page"]').count() > 0
    record("app-level back lands on Upload/Import page", on_upload, f"upload back button={on_upload}")
    shot(page, "nav-01-back-to-upload")

    # Re-enter dashboard for internal stack tests
    open_dashboard(page)

    # --- Internal back/forward ---
    record(
        "forward disabled before any back",
        forward_button(page).is_disabled(),
        f"label={forward_button(page).get_attribute('aria-label')!r}",
    )
    goto_synthlm(page)
    back_label = back_button(page).get_attribute("aria-label") or ""
    record(
        "back button names previous view (Overview)",
        back_label == "Go back to Overview",
        f"aria-label={back_label!r}",
    )
    shot(page, "nav-02-synthlm-header")

    back_button(page).click()
    page.wait_for_timeout(1000)
    on_overview = not synthlm_visible(page)
    fwd_label = forward_button(page).get_attribute("aria-label") or ""
    record(
        "back returns to Overview and enables Forward",
        on_overview and forward_button(page).is_enabled() and "SynthLM" in fwd_label,
        f"overview={on_overview} forward={fwd_label!r}",
    )

    forward_button(page).click()
    page.wait_for_selector("#synthlm-title", timeout=20000)
    page.wait_for_timeout(600)
    record("forward returns to SynthLM", True, "synthlm header visible")

    # --- Breadcrumb ---
    page.get_by_role("button", name="Workspace", exact=True).click()
    page.wait_for_timeout(1000)
    record(
        "breadcrumb Workspace goes to Overview",
        not synthlm_visible(page),
        "breadcrumb click left SynthLM",
    )
    shot(page, "nav-03-breadcrumb-overview")

    # --- Keyboard Alt+Left / Alt+Right ---
    goto_synthlm(page)
    page.locator("h1").first.click()
    page.keyboard.press("Alt+ArrowLeft")
    page.wait_for_timeout(1000)
    went_back = not synthlm_visible(page)
    record("Alt+ArrowLeft goes back", went_back, f"left overview view={went_back}")
    page.keyboard.press("Alt+ArrowRight")
    page.wait_for_selector("#synthlm-title", timeout=20000)
    page.wait_for_timeout(600)
    record("Alt+ArrowRight goes forward", True, "synthlm header visible")

    # --- Scroll restoration ---
    page.get_by_role("button", name="Workspace", exact=True).click()
    page.wait_for_timeout(800)
    page.evaluate("window.scrollTo(0, 700)")
    page.wait_for_timeout(300)
    before = page.evaluate("window.scrollY")
    goto_synthlm(page)
    top_after_nav = page.evaluate("window.scrollY")
    back_button(page).click()
    page.wait_for_timeout(1200)
    after_back = page.evaluate("window.scrollY")
    record(
        "scroll restored on back; new page starts at top",
        before > 200 and top_after_nav < 50 and after_back > 200,
        f"before={before} afterNav={top_after_nav} afterBack={after_back}",
    )

    # --- New navigation after Back truncates Forward ---
    goto_synthlm(page)
    back_button(page).click()
    page.wait_for_timeout(800)
    page.locator("button", has_text="Source Explorer").first.click()
    page.wait_for_timeout(1500)
    record(
        "new destination after back clears forward",
        forward_button(page).is_disabled(),
        f"label={forward_button(page).get_attribute('aria-label')!r}",
    )
    shot(page, "nav-04-source-forward-cleared")
finally:
    rec.dump("navigation")
    print("\npage errors:", rec.page_errors)
    print("bad responses:", rec.bad_responses)
    print("\nSUMMARY")
    for name, status, _ in RESULTS:
        print(f"  {status:4} {name}")
    browser.close()
    pw.stop()
