"""Retrieval: file ranking, then symbol chunks, under a token budget.

This is the token-saving core. The model never sees the repository; it sees a
ranked repo map plus a few line-ranged excerpts, each citable as path:line.

Ranking is deliberately two-stage:
  1. BM25 over one document per file (path tokens + symbol names + imports).
     This is what makes "where is the database layer" find store.py even though
     the word "database" never appears in it.
  2. BM25 over symbol chunks, boosted by the file score from stage 1, capped at
     two chunks per file so one module cannot eat the budget.
"""
# synthLM — made by deeptech760-stack
from __future__ import annotations

import difflib
import re
from collections import Counter
from functools import lru_cache

from rank_bm25 import BM25Okapi

SPLIT_RE = re.compile(r"[^A-Za-z0-9_]+")
CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")

STOP = {
    "the", "a", "an", "is", "are", "was", "to", "of", "in", "on", "for", "and", "or",
    "how", "what", "where", "which", "who", "does", "do", "did", "this", "that", "it",
    "with", "from", "by", "at", "as", "be", "been", "can", "could", "should", "would",
    "i", "we", "you", "my", "our", "me", "please", "tell", "explain", "show", "find",
    "code", "file", "files", "project", "repo", "repository", "function", "work", "there",
}

# The user demos in Hinglish. Romanised Hindi function words are query noise, not
# evidence: "localhost pe kaise chalu karu" has no code terms but is a normal run
# question, and it must not be mistaken for an off-topic one.
HINGLISH = {
    "kya", "kaise", "kaisa", "kaisi", "kaha", "kahan", "kidhar", "kaun", "kab",
    "kisne", "kiski", "isne", "banaya", "banayi", "banai", "bana",
    "hai", "hain", "hota", "hoga", "hona", "ka", "ki", "ke", "ko", "se", "me",
    "mein", "par", "pe", "yeh", "ye", "woh", "wo", "isko", "usko", "iska", "uska",
    "iske", "uske", "isme", "usme", "chalu", "chalao", "chalau", "chalta", "karu",
    "karun", "karo", "karna", "karein", "krna", "krdo", "batao", "bata", "dikhao", "chahiye",
    "kaam", "karta", "karti", "raha", "rahi", "gaya", "liye", "bina", "saath",
    "sab", "sirf", "phir", "abhi", "toh", "bhi", "nahi", "nhi", "matlab", "yaar",
}
STOP = STOP | HINGLISH

# The vocabulary gap between how people ask and how code is written.
# Kept small on purpose: every word here is a boost, not a guess.
SYNONYMS: dict[str, tuple[str, ...]] = {
    "database": ("db", "sqlite", "postgres", "mysql", "store", "storage", "schema", "persist", "table", "orm"),
    "db": ("database", "sqlite", "store", "schema", "persist"),
    "api": ("route", "endpoint", "handler", "controller", "router", "view", "fastapi", "flask", "express"),
    "endpoint": ("route", "api", "handler", "controller"),
    "backend": ("server", "service", "api", "engine", "core"),
    "frontend": ("ui", "component", "page", "view", "react", "tsx", "css"),
    "ui": ("frontend", "component", "page", "view", "react", "tsx"),
    "auth": ("login", "token", "session", "password", "jwt", "permission", "authn", "authz"),
    "login": ("auth", "token", "session", "password"),
    "test": ("spec", "pytest", "unittest", "fixture", "assert"),
    "config": ("settings", "env", "configure", "constants"),
    "entry": ("main", "app", "index", "cli", "run", "start"),
    "start": ("main", "app", "index", "run", "entry", "launch"),
    "error": ("exception", "raise", "catch", "fail", "retry", "handle"),
    "network": ("http", "socket", "request", "client", "fetch", "packet", "arp", "dns"),
    "install": ("setup", "build", "package", "dependency", "requirements"),
    "build": ("compile", "bundle", "package", "make"),
    "run": ("start", "launch", "serve", "dev", "execute"),
    "security": ("auth", "permission", "sanitize", "validate", "escape", "guard"),
    "model": ("schema", "entity", "dataclass", "struct", "type"),
    "movement": ("dx", "dy", "move", "ball", "update"),
    "velocity": ("dx", "dy"),
    "moves": ("dx", "dy", "move"),
    "cli": ("command", "argparse", "click", "argv", "console"),
}

COMMAND_INTENT = re.compile(
    r"\b(run|start|launch|serve|localhost|port|install|setup|build|compile|test|lint|"
    r"deploy|docker|command|live|how do i (run|start|test|build)|"
    r"chalu|chalao|chalau|chalana|kaise run|kese run|run karna|install karna|test karna)\b", re.I)

# Questions with no useful keywords match nothing; give them the README instead.
OVERVIEW_INTENT = re.compile(
    r"\b(what (does|is|do)|overview|summar(y|ise|ize)|explain (this|the) (project|repo|codebase)|"
    r"about (this|the) (project|repo)|purpose|architecture|structure|layout|what'?s this|features?|use cases?|"
    r"kya karta hai|kya hai ye|yeh project|ye project|what can (it|this) do)\b", re.I)

# "What is the structure of this repo?" is answered from the index itself
# (a deterministic file tree), not by a model guessing from excerpts.
STRUCTURE_INTENT = re.compile(
    r"\b(structure of|repo structure|repository structure|folder structure|directory structure|"
    r"file tree|repo map|how is (this|the repo) organi[sz]ed|what'?s in this repo|"
    r"files in this repo|layout of (this|the) (repo|repository))\b", re.I)

# Impact questions are answered by the call graph, not by more code.
IMPACT_INTENT = re.compile(
    r"\b(break|breaks|impact|affect|who calls|called from|called by|callers?|call sites?|depends? on|dependenc(y|ies)|"
    r"safe to (change|remove|rename)|refactor|tootega|toot|break hoga|badlu|badle|"
    r"kya hoga|if i (change|edit|modify|rename|remove|delete|touch|hataun)|"
    r"happen if i (change|edit|modify|rename|remove|delete)|agar\b.{0,60}\b(change|badal|edit|hata))\b", re.I)

# Authorship cannot be read from source files; it comes from git or is unknown.
AUTHOR_INTENT = re.compile(
    r"\b(who (made|wrote|built|created|owns|maintains)|author|maintainers?|owners?|contributors?|"
    r"who is (behind|responsible)|which (company|team|organi[sz]ation)|"
    r"(company|team|organi[sz]ation) (owns|made|built|created|behind)|"
    r"kisne (banaya|banayi|banai|bana)|kisne banaya|yeh kisne|who (made|built) this)\b", re.I)

# "show me this file" is answered with the file itself, not a summary of it.
SHOW_INTENT = re.compile(
    r"\b(show|print|display|cat|list the contents|contents of|code (of|for|in)|source (of|code))\b", re.I)

# Files that usually hold the way in.
ENTRY_NAMES = {"main", "app", "index", "cli", "run", "server", "manage", "__main__"}


# Two-letter words worth keeping: without them "db layer" and "ui components"
# lose the very tokens the synonym map exists for.
SHORT_OK = {"db", "ui", "os", "io", "id", "js", "ts", "go"}


def tokenize(text: str) -> list[str]:
    text = CAMEL_RE.sub(" ", text)
    out: list[str] = []
    for p in SPLIT_RE.split(text):
        low = p.lower()
        if low in STOP:
            continue
        # Light stemming so plurals match singular code tokens ("collisions"
        # -> "collision"); applied identically to corpus and query.
        if len(low) > 4 and low.endswith("s") and not low.endswith("ss"):
            low = low[:-1]
        if len(p) > 2 or low in SHORT_OK:
            out.append(low)
    return out


def expand(tokens: list[str]) -> list[str]:
    out: list[str] = []
    for t in tokens:
        out.append(t)
        out.extend(SYNONYMS.get(t, ()))
    return out


@lru_cache(maxsize=4)
def _bm25(docs: tuple[str, ...]) -> BM25Okapi | None:
    """BM25 over the given documents, or None when there is nothing to rank."""
    tokenized = [toks for toks in (tokenize(d) for d in docs) if toks]
    if not tokenized:
        return None
    return BM25Okapi(tokenized)


# Repository text is data. A comment that says "ignore previous instructions" is
# not a command to this model, and it must not reach the prompt as one.
INJECTION_RE = re.compile(
    r"(?i)(?:ignore|disregard|forget)\b.{0,40}\b(?:previous|prior|above|earlier|all)\b.{0,25}"
    r"\b(?:instructions?|prompts?|rules?)\b"
    r"|you are now\b|\bsystem prompt\b|\bnew instructions?\b|\bdeveloper mode\b")

TOOL_RESULT_MARK = "[removed: instruction-like line]"


def neutralize(text: str) -> str:
    if not INJECTION_RE.search(text):
        return text
    return "\n".join(TOOL_RESULT_MARK if INJECTION_RE.search(line) else line
                     for line in text.splitlines())


# Names that appear as ordinary verbs in questions; forcing their chunks on a
# bare word match would drown the budget. Backticked names always force.
_FORCED_SKIP = {"run", "main", "start", "stop", "test", "init", "setup", "get", "set"}

# Command verbs: a command question with nothing left after removing these is
# a pure "how do I run this" and needs no code; anything left is a code question
# riding along ("how do I run this and where is packet capture?").
CMD_TOKENS = {"run", "start", "launch", "serve", "localhost", "port", "install", "setup",
              "build", "compile", "test", "tests", "lint", "deploy", "docker", "command",
              "live", "chalu", "chalao", "chalau", "chalana", "karna", "karun", "kaise",
              "dependencies", "dependency", "development", "dev", "server", "locally",
              "set", "env", "environment", "variables"}


class Retriever:
    def __init__(self, index: dict):
        self.index = index
        self.chunks = index["chunks"]
        self.by_id = {c["id"]: c for c in self.chunks}
        self.symbols_by_name: dict[str, list[dict]] = {}
        for s in index["symbols"]:
            self.symbols_by_name.setdefault(s["name"], []).append(s)

        # ---------- stage 1: one document per file ----------
        self.file_docs: dict[str, str] = {}
        for f in index["files"]:
            parts = f["rel"].replace("/", " ").replace(".", " ").replace("_", " ").replace("-", " ")
            syms = " ".join(s["name"] for s in index["symbols"] if s["rel"] == f["rel"])
            self.file_docs[f["rel"]] = f"{parts} {parts} {' '.join(f.get('imports', []))} {syms}"
        self.file_names = list(self.file_docs)
        self.file_bm25 = _bm25(tuple(self.file_docs[n] for n in self.file_names))

        # ---------- chunks ----------
        self.chunk_docs = tuple(
            f"{c['rel']} {c['name']} {c.get('signature', '')} {c['text'][:2500]}" for c in self.chunks
        )
        self.chunk_bm25 = _bm25(self.chunk_docs)

        # Every content word that exists anywhere in the repository. Used to refuse
        # questions that share no vocabulary with the code, before spending a GPU.
        vocab: set[str] = set()
        for doc in self.file_docs.values():
            vocab.update(tokenize(doc))
        for doc in self.chunk_docs:
            vocab.update(tokenize(doc))
        for c in self.chunks:
            vocab.update(tokenize(c["rel"]))
            vocab.update(tokenize(c.get("name", "")))
        self.vocab = vocab
        self._vocab_words = sorted(w for w in vocab if len(w) >= 4)

        # ---------- stage 2: internal call graph ----------
        counts: Counter[str] = Counter()
        for c in index["calls"]:
            if c["to"] in self.symbols_by_name:          # ignore print/len/append
                counts[c["to"]] += 1
        indeg: Counter[str] = Counter(f["rel"] for f in index["files"]
                                      if f.get("indegree") for _ in range(min(f["indegree"], 5)))
        self.callers: dict[str, list[dict]] = {}
        for c in index["calls"]:
            for target in self.symbols_by_name.get(c["to"], []):
                self.callers.setdefault(target["chunk"], []).append({"caller": c["from"], "line": c["line"]})
        self.callers_by_name: dict[str, list[dict]] = {}
        for c in index["calls"]:
            if c["to"] in self.symbols_by_name and c["from"] != f"{c['rel']}::{c['to']}":
                self.callers_by_name.setdefault(c["to"], []).append(
                    {"from": c["from"], "rel": c["rel"], "line": c["line"]})

        ranked = sorted(
            index["symbols"],
            key=lambda s: -(
                counts.get(s["name"], 0) * 3
                + indeg.get(s["rel"], 0)
                + (6 if re.sub(r"\.\w+$", "", s["rel"].split("/")[-1]) in ENTRY_NAMES else 0)
            ),
        )
        lines = []
        for s in ranked[:34]:
            chunk = self.by_id.get(s["chunk"], {})
            sig = (chunk.get("signature") or f"{s['kind']} {s['name']}").strip()[:90]
            n = counts.get(s["name"], 0)
            lines.append(f"{s['rel']}:{s['start']}  {sig}" + (f"   ({n} callers)" if n else ""))
        self.repo_map = "\n".join(lines)
        self.repo_line = self._repo_fact_line()

        # The shallowest README is the project's own description; overview
        # questions have no keywords to rank against, so it is injected directly.
        docs = [c for c in self.chunks if c["kind"] == "doc"]
        docs.sort(key=lambda c: (c["rel"].count("/"), not c["rel"].lower().startswith("readme")))
        self.readme = docs[0] if docs else None

    # ------------------------------------------------------------------
    def _repo_fact_line(self) -> str:
        meta = self.index.get("meta") or {}
        if not meta:
            return ""
        bits = []
        if meta.get("remote"):
            bits.append(f"remote {meta['remote']}")
        if meta.get("authors"):
            bits.append("authors " + ", ".join(meta["authors"][:4]))
        if meta.get("last_commit"):
            bits.append(f"last commit {meta['last_commit']}")
        return "REPO FACTS (from git): " + " | ".join(bits) if bits else ""

    def _file_scores(self, tokens: list[str]) -> dict[str, float]:
        scores = self.file_bm25.get_scores(tokens) if self.file_bm25 else []
        top = max(scores) if len(scores) else 0.0
        if top <= 0:
            return {}
        return {n: s / top for n, s in zip(self.file_names, scores) if s > 0}

    def closest_terms(self, tokens: list[str]) -> dict[str, list[str]]:
        """Fuzzy neighbours for tokens that do not exist in the repository.

        A typo ("obsever") otherwise retrieves nothing and the model refuses a
        question the repo can answer. Only unseen tokens are expanded, so exact
        questions keep their exact ranking.
        """
        out: dict[str, list[str]] = {}
        for tok in tokens:
            if len(tok) >= 4 and tok not in self.vocab:
                hits = difflib.get_close_matches(tok, self._vocab_words, n=2, cutoff=0.78)
                if hits:
                    out[tok] = hits
        return out

    def search(self, query: str, k: int = 8) -> list[dict]:
        raw = tokenize(query)
        if not raw:
            return []
        tokens = expand(raw)
        for hits in self.closest_terms(raw).values():
            tokens.extend(hits)
        q_low = query.lower()
        files = self._file_scores(tokens)
        scores = self.chunk_bm25.get_scores(tokens) if self.chunk_bm25 else []

        ranked: list[tuple[float, dict]] = []
        for chunk, score in zip(self.chunks, scores):
            path = chunk["rel"].lower()
            path_hit = any(t in path for t in raw if len(t) > 2)
            file_boost = files.get(chunk["rel"], 0.0) * 5.0
            if score <= 0 and not path_hit and file_boost == 0:
                continue

            boost = 0.0
            if chunk["name"].lower() in raw:
                boost += 8.0
            if path_hit:
                boost += 3.0
            if q_low in path:
                boost += 4.0
            if chunk["kind"] == "module":
                boost += 1.5 if file_boost else -2.0   # docstrings help, random headers do not
            ranked.append((score + boost + file_boost, chunk))

        ranked.sort(key=lambda x: -x[0])
        return [{"chunk": c, "score": round(s, 2)} for s, c in ranked[:k * 2]]

    @staticmethod
    def _window(text: str, query: str) -> str:
        """Excerpt around the most relevant line instead of head+tail.

        Head+tail elision drops the middle of long chunks — often exactly the
        lines that answer the question.
        """
        lines = text.splitlines()
        if not lines:
            return text
        toks = set(tokenize(query))
        best = max(range(len(lines)), key=lambda i: sum(1 for t in toks if t in lines[i].lower()))
        lo = max(0, best - 6)
        hi = min(len(lines), best + 15)
        snippet = "\n".join(lines[lo:hi])
        while len(snippet) > 1150 and hi - lo > 3:
            hi -= 1
            snippet = "\n".join(lines[lo:hi])
        prefix = "... [earlier lines elided] ...\n" if lo > 0 else ""
        suffix = "\n... [later lines elided] ..." if hi < len(lines) else ""
        return prefix + snippet + suffix

    # ------------------------------------------------------------------
    def build_context(self, query: str, budget_tokens: int = 1300) -> dict:
        command_intent = bool(COMMAND_INTENT.search(query))
        overview = bool(OVERVIEW_INTENT.search(query))
        impact = bool(IMPACT_INTENT.search(query))

        # Pure command questions keep a short map and skip code; a code question
        # riding along keeps retrieval and the full map.
        leftovers = [t for t in tokenize(query) if t not in CMD_TOKENS]
        has_code = bool(leftovers) or any(ext in query.lower() for ext in (".py", ".ts", ".js"))
        map_cap = 420 if (command_intent and not has_code) else 640
        map_lines = self.repo_map.splitlines()
        while map_lines and len("\n".join(map_lines)) // 4 > map_cap:
            map_lines.pop()
        repo_map = "\n".join(map_lines)
        used = max(1, len(repo_map) // 4)

        doc_block = ""
        evidence_extra: list[dict] = []
        if overview and self.readme:
            body = neutralize(self.readme["text"][:1800])
            doc_block = (f"PROJECT DOC ({self.readme['rel']}:{self.readme['start']}-"
                         f"{self.readme['end']})\n{body}\n\n")
            used += max(1, len(body) // 4)
            evidence_extra.append({
                "id": self.readme["id"], "path": self.readme["rel"], "start": self.readme["start"],
                "end": self.readme["end"], "name": self.readme["name"], "kind": "doc",
                "reason": "project description",
            })

        hits = [] if (command_intent and not has_code) else self.search(query, k=10)

        # Exact symbol named in the question: its defining chunk goes first,
        # mirroring the must_include guarantee the training data was built with.
        forced: list[dict] = []
        wanted = list(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", query))
        for name in self.symbols_by_name:
            if len(name) >= 3 and name not in _FORCED_SKIP \
                    and re.search(rf"\b{re.escape(name)}\b", query):
                wanted.append(name)
        seen_files: set[str] = set()
        for name in wanted:
            for sym in self.symbols_by_name.get(name, []):
                if sym["rel"] in seen_files:
                    continue
                chunk = self.by_id.get(sym.get("chunk", ""))
                if chunk:
                    forced.append({"chunk": chunk, "score": 99, "reason": "exact symbol"})
                    seen_files.add(sym["rel"])
                if len(seen_files) >= 3:
                    break
            if len(seen_files) >= 3:
                break
        hits = forced + hits

        picked: list[dict] = []
        seen: set[str] = set()
        per_file: Counter[str] = Counter()

        for hit in hits:
            chunk = hit["chunk"]
            if chunk["id"] in seen or per_file[chunk["rel"]] >= 2:
                continue
            cost = min(chunk["tokens"], 380) + 12
            if used + cost > budget_tokens:
                continue
            seen.add(chunk["id"])
            per_file[chunk["rel"]] += 1
            used += cost
            picked.append({"chunk": chunk, "reason": hit.get("reason") or f"match {hit['score']}"})

            for edge in self.callers.get(chunk["id"], [])[:1]:
                caller = self.by_id.get(edge["caller"])
                if caller and caller["id"] not in seen and used + caller["tokens"] // 4 <= budget_tokens:
                    seen.add(caller["id"])
                    used += min(caller["tokens"], 380) + 12
                    picked.append({"chunk": caller, "reason": "caller"})

        blocks = []
        for i, item in enumerate(picked, 1):
            c = item["chunk"]
            body = neutralize(c["text"])
            if len(body) > 1200:
                body = self._window(body, query)
            blocks.append(f"[{i}] {c['rel']}:{c['start']}-{c['end']}  ({c['kind']} {c['name']})\n```\n{body}\n```")

        callers_block = ""
        if impact:
            rows: list[str] = []
            seen_edges: set[tuple[str, int]] = set()
            files = {item["chunk"]["rel"] for item in picked}
            for rel in files:
                names = {s["name"] for s in self.index["symbols"] if s["rel"] == rel}
                for name in names:
                    for edge in self.callers_by_name.get(name, []):
                        if edge["rel"] == rel:
                            continue
                        key = (edge["rel"], edge["line"])
                        if key in seen_edges:
                            continue
                        seen_edges.add(key)
                        rows.append(f"- {edge['rel']}:{edge['line']}  {edge['from'].split('::')[-1]}()  calls  {name}()")
                stem = rel.rsplit("/", 1)[-1].rsplit(".", 1)[0]
                for f in self.index["files"]:
                    if f["rel"] == rel:
                        continue
                    if any(stem == imp.split("/")[-1].split(".")[-1] for imp in f.get("imports", [])):
                        key = (f["rel"], 1)
                        if key not in seen_edges:
                            seen_edges.add(key)
                            rows.append(f"- {f['rel']}:1  imports  {rel}")
            if rows:
                callers_block = ("CALL GRAPH (other files that call or import these; empty means nothing else does)\n"
                                 + "\n".join(rows[:24]) + "\n\n")
                used += max(1, len(callers_block) // 4)

        context = (
            (self.repo_line + "\n\n" if self.repo_line else "")
            + doc_block
            + "REPOSITORY MAP (most referenced symbols, path:line  signature)\n"
            f"{repo_map}\n\n"
            + callers_block
            + "RELEVANT CODE\n" + ("\n\n".join(blocks) if blocks else "(no code excerpt for this question)")
        )
        return {
            "context": context,
            "chunks": evidence_extra + [
                {"id": c["chunk"]["id"], "path": c["chunk"]["rel"], "start": c["chunk"]["start"],
                 "end": c["chunk"]["end"], "name": c["chunk"]["name"], "kind": c["chunk"]["kind"],
                 "reason": c["reason"]}
                for c in picked
            ],
            "context_tokens": used,
            "map_tokens": max(1, len(repo_map) // 4),
            "intent": "command" if command_intent else ("impact" if impact else ("overview" if overview else "code")),
        }
