"""Index builder: files -> chunks + symbols + call edges, persisted to JSON."""
# synthLM — made by deeptech760-stack
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

from .repo import read_text, scan_repo
from .parser import parse_file

# Index cache lives beside the platform's other local state (backend/data/,
# gitignored), one JSON per repository root. Overridable for tests, and
# follows CODERED_DATA_DIR so serverless deploys can point everything at /tmp.
DATA_DIR = Path(
    os.environ.get("SYNTHLM_INDEX_DIR")
    or (
        Path(os.environ["CODERED_DATA_DIR"]) / "synthlm-index"
        if os.environ.get("CODERED_DATA_DIR")
        else Path(__file__).resolve().parent.parent.parent / "data" / "synthlm-index"
    )
)
MAX_CHUNK_CHARS = 6000
MODULE_HEAD_LINES = 60
MD_SECTION_CHARS = 2400
HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$", re.M)


def md_chunks(rel: str, source: str) -> list[dict]:
    """Split a markdown file on headings, so README answers 'what is this'.

    Documentation is where 'what does this project do' actually lives; without
    it a 3B model only sees imports and guesses.
    """
    lines = source.splitlines()
    heads = list(HEADING_RE.finditer(source))
    if not heads:
        heads = []
    out: list[dict] = []
    bounds = [(m.start(), m.group(2).strip()) for m in heads] or [(0, Path(rel).stem)]
    for i, (pos, title) in enumerate(bounds):
        end_pos = bounds[i + 1][0] if i + 1 < len(bounds) else len(source)
        body = source[pos:end_pos].strip()
        if len(body) < 20:
            continue
        start = source[:pos].count("\n") + 1
        end = start + body.count("\n")
        if end > len(lines):
            end = len(lines)
        out.append({
            "id": f"{rel}::{title[:40]}:{start}", "rel": rel, "kind": "doc", "name": title[:60],
            "start": start, "end": end, "text": body[:MD_SECTION_CHARS],
            "tokens": _tokens(body), "signature": f"# {title[:70]}",
        })
    return out


def _hash(root: str) -> str:
    return hashlib.sha1(root.encode("utf-8")).hexdigest()[:12]


def file_authors(root: str, rel: str, limit: int = 3) -> list[dict]:
    """Per-file authorship from git. Returns [{name, commits}], newest first."""
    try:
        out = subprocess.run(["git", "-C", root, "log", "--follow", "--format=%an", "--", rel],
                             capture_output=True, text=True, timeout=10,
                             encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return []
    if out.returncode != 0:
        return []
    counts: dict[str, int] = {}
    for line in out.stdout.splitlines():
        name = line.strip()
        if name:
            counts[name] = counts.get(name, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])[:limit]
    return [{"name": n, "commits": c} for n, c in ranked]


def _tokens(text: str) -> int:
    return max(1, len(text) // 4)


def git_meta(root: str) -> dict:
    """Author/remote facts straight from git. The only honest source for 'who made this'."""
    def git(*args: str) -> str:
        try:
            out = subprocess.run(["git", "-C", root, *args], capture_output=True,
                                 text=True, timeout=8, encoding="utf-8", errors="replace")
            return out.stdout.strip() if out.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""

    if not git("rev-parse", "--is-inside-work-tree"):
        return {}
    authors = [ln for ln in git("log", "--format=%an <%ae>", "-n", "200").splitlines() if ln]
    uniq: list[str] = []
    for a in authors:
        if a not in uniq:
            uniq.append(a)
    return {
        "remote": git("config", "--get", "remote.origin.url"),
        "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
        "authors": uniq[:8],
        "commits": len(authors),
        "first_commit": git("log", "--reverse", "--format=%ad", "--date=short", "-n", "1"),
        "last_commit": git("log", "-1", "--format=%ad", "--date=short"),
    }


def _mtime(path: str) -> float:
    try:
        return round(Path(path).stat().st_mtime, 3)
    except OSError:
        return 0.0


def build_index(root: str) -> dict:
    started = time.time()
    scan = scan_repo(root)
    root_path = Path(scan["root"])
    files: list[dict] = []
    chunks: list[dict] = []
    symbols: list[dict] = []
    calls: list[dict] = []
    errors: list[dict] = []

    for f in scan["files"]:
        rel, lang = f["rel"], f["lang"]
        try:
            source = read_text(f["abs"])
        except OSError as exc:
            errors.append({"file": rel, "error": str(exc)})
            continue
        lines = source.splitlines()
        if not lines:
            continue

        if lang == "markdown":
            doc_chunks = md_chunks(rel, source)
            chunks.extend(doc_chunks)
            files.append({"rel": rel, "lang": lang, "loc": len(lines), "imports": [], "symbols": 0,
                          "abs": f["abs"], "mtime": _mtime(f["abs"])})
            continue

        parsed = parse_file(rel, lang, source)

        # module chunk: header of the file (imports, top-level constants)
        head_end = min(len(lines), MODULE_HEAD_LINES)
        head_text = "\n".join(lines[:head_end])
        chunks.append({
            "id": f"{rel}::module", "rel": rel, "kind": "module", "name": Path(rel).stem,
            "start": 1, "end": head_end, "text": head_text[:MAX_CHUNK_CHARS],
            "tokens": _tokens(head_text),
        })

        for sym in parsed["symbols"]:
            start, end = sym["start"], sym["end"]
            if end < start or start < 1:
                continue
            body = "\n".join(lines[start - 1:end])
            cid = f"{rel}::{sym['name']}:{start}"
            chunks.append({
                "id": cid, "rel": rel, "kind": sym["kind"], "name": sym["name"],
                "start": start, "end": end, "text": body[:MAX_CHUNK_CHARS],
                "tokens": _tokens(body), "signature": sym.get("signature", ""),
            })
            symbols.append({
                "name": sym["name"], "kind": sym["kind"], "rel": rel,
                "start": start, "end": end, "chunk": cid,
            })

        # HTML files: code lives inline anywhere in the file, so index the
        # whole page in windows, not just the head chunk above.
        if lang == "html":
            step = 80
            for i in range(0, len(lines), step):
                window = "\n".join(lines[i:i + step])
                if not window.strip():
                    continue
                chunks.append({
                    "id": f"{rel}::win{i}", "rel": rel, "kind": "module", "name": Path(rel).stem,
                    "start": i + 1, "end": min(len(lines), i + step),
                    "text": window[:MAX_CHUNK_CHARS], "tokens": _tokens(window),
                })

        for cname, cstart, _cend, inside in parsed["calls"]:
            calls.append({"from": f"{rel}::{inside}", "to": cname, "rel": rel, "line": cstart})

        files.append({
            "rel": rel, "lang": lang, "loc": len(lines),
            "imports": sorted(set(parsed["imports"]))[:80],
            "symbols": len(parsed["symbols"]),
            "abs": f["abs"], "mtime": _mtime(f["abs"]),
        })

    # ---- importance: who is called the most, which files are imported ----
    name_counts: dict[str, int] = {}
    for c in calls:
        name_counts[c["to"]] = name_counts.get(c["to"], 0) + 1

    basename_to_rel = {Path(f["rel"]).stem: f["rel"] for f in files}
    file_indegree: dict[str, int] = {f["rel"]: 0 for f in files}
    for f in files:
        for imp in f["imports"]:
            for part in reversed(imp.replace("\\", "/").split("/")):
                stem = Path(part).stem
                target = basename_to_rel.get(stem)
                if target and target != f["rel"]:
                    file_indegree[target] = file_indegree.get(target, 0) + 1
                    break

    for sym in symbols:
        sym["importance"] = name_counts.get(sym["name"], 0) + file_indegree.get(sym["rel"], 0)
    for f in files:
        f["indegree"] = file_indegree.get(f["rel"], 0)

    langs: dict[str, int] = {}
    for f in files:
        langs[f["lang"]] = langs.get(f["lang"], 0) + 1

    index = {
        "root": scan["root"],
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "build_ms": int((time.time() - started) * 1000),
        "meta": git_meta(scan["root"]),
        "files": files,
        "chunks": chunks,
        "symbols": symbols,
        "calls": calls,
        "errors": errors,
        "stats": {
            "files": len(files),
            "chunks": len(chunks),
            "symbols": len(symbols),
            "calls": len(calls),
            "loc": sum(f["loc"] for f in files),
            "languages": dict(sorted(langs.items(), key=lambda kv: -kv[1])),
            "skipped": scan["skipped"],
            "index_tokens": _tokens("".join(c["text"] for c in chunks)),
        },
    }
    save_index(index)
    return index


def save_index(index: dict) -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / f"{_hash(index['root'])}.json"
    path.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    latest = DATA_DIR / "latest.txt"
    latest.write_text(str(path), encoding="utf-8")
    return path


def load_index(root: str) -> dict | None:
    path = DATA_DIR / f"{_hash(str(Path(root).expanduser().resolve()))}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def load_latest() -> dict | None:
    latest = DATA_DIR / "latest.txt"
    if not latest.exists():
        return None
    path = Path(latest.read_text(encoding="utf-8").strip())
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


# ------------------------------ snippets ------------------------------

def snippet(index: dict, rel: str, start: int, end: int | None = None, max_lines: int = 80) -> dict:
    """Read a line range from the indexed repo, read-only."""
    root = Path(index["root"])
    target = (root / rel).resolve()
    if root not in target.parents and target != root:
        raise ValueError("path escapes repository root")
    if not target.is_file():
        raise FileNotFoundError(rel)
    lines = read_text(target).splitlines()
    start = max(1, int(start))
    end = min(len(lines), int(end or start + max_lines - 1), start + max_lines - 1)
    text = "\n".join(f"{i:>5}  {lines[i - 1]}" for i in range(start, end + 1))
    return {"path": rel, "start": start, "end": end, "text": text, "total_lines": len(lines)}
