"""Deterministic impact analysis.

"What breaks if I change X" is a graph query, not a language task. A 3B model
guesses at this; the call graph knows. No model is called for these answers.
"""
# synthLM — made by deeptech760-stack
from __future__ import annotations

from pathlib import Path

from .retrieve import Retriever, IMPACT_INTENT  # noqa: F401  (re-exported for callers)


def _ambiguous_names(index: dict) -> set[str]:
    """Names defined in more than one file are not evidence of a dependency."""
    owners: dict[str, set[str]] = {}
    for s in index["symbols"]:
        owners.setdefault(s["name"], set()).add(s["rel"])
    return {name for name, files in owners.items() if len(files) > 1}


def _render(index: dict, target: dict, retr: Retriever) -> dict:
    rel = target["rel"]
    symbols = [s for s in index["symbols"] if s["rel"] == rel]
    names = {s["name"] for s in symbols} - _ambiguous_names(index)

    callers: list[dict] = []
    seen: set[tuple[str, int]] = set()
    for name in names:
        for edge in retr.callers_by_name.get(name, []):
            if edge["rel"] == rel:
                continue
            key = (edge["rel"], edge["line"])
            if key in seen:
                continue
            seen.add(key)
            callers.append({"path": edge["rel"], "line": edge["line"],
                            "caller": edge["from"].split("::")[-1], "symbol": name})

    stem = Path(rel).stem
    importers = []
    for f in index["files"]:
        if f["rel"] == rel:
            continue
        if any(stem == imp.replace("\\", "/").split("/")[-1].split(".")[-1] for imp in f.get("imports", [])):
            importers.append({"path": f["rel"]})

    tests = [c for c in callers if "test" in c["path"].lower()]
    others = [c for c in callers if c not in tests]

    lines = [f"Changing `{rel}`:", ""]
    if others:
        lines.append(f"Callers ({len(others)})")
        for c in others[:14]:
            lines.append(f"- `{c['path']}:{c['line']}` — `{c['caller']}()` calls `{c['symbol']}()`")
        if len(others) > 14:
            lines.append(f"- … and {len(others) - 14} more")
        lines.append("")
    if importers:
        lines.append(f"Import this module ({len(importers)})")
        for i in importers[:8]:
            lines.append(f"- `{i['path']}`")
        lines.append("")
    if tests:
        lines.append(f"Tests that exercise it ({len(tests)})")
        for t in tests[:6]:
            lines.append(f"- `{t['path']}:{t['line']}`")
        lines.append("")
    if not callers and not importers:
        lines.append("No other indexed file calls or imports this module. Changing its internals is low risk.")
        lines.append("")

    lines.append(f"Symbols in the file: " + (", ".join(f"`{s['name']}`" for s in symbols[:12]) or "none"))
    return {
        "answer": "\n".join(lines),
        "citations": [{"path": c["path"], "line": c["line"], "end": c["line"], "ok": True,
                       "matched": "graph"} for c in (others + tests)[:12]]
                     + [{"path": i["path"], "line": 1, "end": 1, "ok": True, "matched": "graph"} for i in importers[:6]],
        "target": rel,
    }


def impact_for(index: dict, rel: str, retr: Retriever) -> dict | None:
    """Impact for a known file, no retrieval guessing. Used by training-data export."""
    base = next((c for c in retr.chunks if c["rel"] == rel), None)
    if not base:
        return None
    return _render(index, base, retr)


def impact_answer(index: dict, question: str, retr: Retriever) -> dict | None:
    """Resolve the question to a file, then report reverse dependencies."""
    hits = retr.search(question, k=1)
    if not hits:
        return None
    return _render(index, hits[0]["chunk"], retr)
