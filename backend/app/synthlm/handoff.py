"""Handoff pack: what the small model gives the big model."""
# synthLM — made by deeptech760-stack
from __future__ import annotations

import time
from pathlib import Path

from .llm import estimate_tokens


def _ambiguous(index: dict) -> set[str]:
    """Names defined in several files say nothing about importance."""
    owners: dict[str, set[str]] = {}
    for s in index["symbols"]:
        owners.setdefault(s["name"], set()).add(s["rel"])
    return {name for name, files in owners.items() if len(files) > 1}


def build_handoff(index: dict, question: str, answer: str, citations: list[dict],
                  commands: str, stats: dict | None = None, evidence: list[dict] | None = None) -> dict:
    skip = _ambiguous(index)
    candidates = [s for s in index["symbols"]
                  if s["name"] not in skip and "test" not in s["rel"].lower()
                  and not s["rel"].lower().startswith(("test", "scripts/", "docs/"))]
    top = sorted(candidates, key=lambda s: -s.get("importance", 0))[:10]
    langs = ", ".join(f"{k} ({v})" for k, v in index["stats"]["languages"].items()) or "unknown"
    bad = [c for c in citations if not c.get("ok")]

    lines = [
        f"# Handoff â€” {Path(index['root']).name}",
        f"Generated {time.strftime('%Y-%m-%d %H:%M')} by synthLM (read-only).",
        "",
        "## Snapshot",
        f"- Path: `{index['root']}`",
        f"- Files indexed: {index['stats']['files']} Â· symbols: {index['stats']['symbols']} Â· "
        f"call edges: {index['stats']['calls']} Â· lines: {index['stats']['loc']}",
        f"- Languages: {langs}",
        f"- Indexed at: {index['built_at']}",
        "",
        "## Stack and commands (verified from manifests)",
        commands or "- none detected",
        "",
        "## Entry points and most referenced symbols",
    ]
    for s in top:
        lines.append(f"- `{s['rel']}:{s['start']}` â€” {s['kind']} `{s['name']}` (referenced {s.get('importance', 0)}x)")

    lines += ["", "## Question", question.strip(), "", "## Analyst answer", answer.strip() or "(empty)"]

    if citations:
        lines += ["", "## Citations"]
        for c in citations:
            mark = "ok" if c.get("ok") else "UNVERIFIED"
            lines.append(f"- `{c['path']}:{c['line']}` [{mark}]" + (f" â€” {c['reason']}" if c.get("reason") else ""))

    if evidence:
        lines += ["", "## Evidence files"]
        for e in evidence[:8]:
            lines.append(f"- `{e['path']}:{e['start']}-{e['end']}` ({e['kind']} {e['name']}) â€” {e.get('reason','')}")

    if bad:
        lines += ["", "## Warnings", f"- {len(bad)} citation(s) could not be verified against the repository. Treat those lines as unconfirmed."]

    lines += [
        "",
        "## Next actions for the executing agent",
        "1. Open the cited files before changing anything.",
        "2. Confirm the run command from the manifest, do not trust the summary above alone.",
        "3. If a needed file is missing from Evidence, request it explicitly.",
    ]

    body = "\n".join(lines)
    tokens = estimate_tokens(body)
    return {
        "markdown": body,
        "tokens": tokens,
        "saved_vs_repo": max(0, index["stats"].get("index_tokens", 0) - tokens),
        "stats": stats or {},
    }

