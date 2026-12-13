"""Shared Playwright harness for CodeAtlas Intel SynthLM E2E verification.

Run scripts with:  python tests/e2e/<script>.py
Artifacts (screenshots + logs) land in tests/e2e/artifacts/.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE_URL = "http://localhost:5173/codered/"
ARTIFACTS = Path(__file__).resolve().parent / "artifacts"
ARTIFACTS.mkdir(parents=True, exist_ok=True)


class Recorder:
    """Collects console errors, page errors and failed network responses."""

    def __init__(self) -> None:
        self.console: list[str] = []
        self.page_errors: list[str] = []
        self.failed_requests: list[dict] = []
        self.bad_responses: list[dict] = []

    def attach(self, page: Page) -> None:
        page.on(
            "console",
            lambda m: self.console.append(f"[{m.type}] {m.text}"),
        )
        page.on("pageerror", lambda e: self.page_errors.append(str(e)))
        page.on(
            "requestfailed",
            lambda r: self.failed_requests.append(
                {
                    "url": r.url,
                    "method": r.method,
                    "failure": (r.failure or ""),
                }
            ),
        )

        def on_response(resp) -> None:
            if resp.status >= 400:
                self.bad_responses.append(
                    {"status": resp.status, "url": resp.url, "method": resp.request.method}
                )

        page.on("response", on_response)

    def dump(self, name: str) -> None:
        out = ARTIFACTS / f"console-{name}.json"
        out.write_text(
            json.dumps(
                {
                    "console": self.console,
                    "page_errors": self.page_errors,
                    "failed_requests": self.failed_requests,
                    "bad_responses": self.bad_responses,
                },
                indent=2,
            ),
            encoding="utf-8",
        )


def launch(rec: Recorder, width: int = 1280, height: int = 900):
    pw = sync_playwright().start()
    browser = pw.chromium.launch()
    context = browser.new_context(viewport={"width": width, "height": height})
    page = context.new_page()
    rec.attach(page)
    return pw, browser, context, page


def shot(page: Page, name: str) -> str:
    path = ARTIFACTS / f"{name}.png"
    page.screenshot(path=str(path), full_page=False)
    print(f"[shot] {path.name}")
    return str(path)


def inner_text_safe(page: Page, selector: str) -> str:
    loc = page.locator(selector).first
    try:
        return loc.inner_text(timeout=3000)
    except Exception:
        return ""
