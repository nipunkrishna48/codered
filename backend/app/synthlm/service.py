"""Adapter: the vendored synthLM analyst, scoped to a platform project.

The analyst only needs a repository root. Nothing in this package imports the
source analyzer, the graph engine or project intelligence, so SynthLM stays
independent and still runs standalone from its own project.

Answering logic mirrors synthLM's original server (deterministic routes first,
model only for the remainder) so behaviour does not drift from the tested app.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import threading
import time
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

import httpx

from app.config import ALLOW_PRIVATE_LLM_URLS

from .guard import precheck, resolve_target, retrieval_question
from .handoff import build_handoff
from .impact import impact_answer
from .index import build_index, load_index, snippet
from .llm import (BRIEF_INTENT, DEFAULT_MODEL, OLLAMA_URL, build_messages, estimate_tokens,
                  health, repair_answer, stream_chat, synth_messages, verified_citations)
from .retrieve import (AUTHOR_INTENT, CMD_TOKENS, COMMAND_INTENT, IMPACT_INTENT,
                       OVERVIEW_INTENT, SHOW_INTENT, STRUCTURE_INTENT, Retriever,
                       neutralize, tokenize)
from .runbook import build_runbook, compact_commands

MAX_HISTORY_TURNS = 4
DEFAULT_BUDGET = 1300


class AnalystError(RuntimeError):
    """Raised when the project workspace cannot be indexed."""


class Analyst:
    """One indexed repository. Built lazily, refreshed when files change."""

    def __init__(self, project_id: str, root: str) -> None:
        self.project_id = project_id
        self.root = str(Path(root))
        self.index: dict | None = None
        self.retriever: Retriever | None = None
        self.runbook: dict = {}
        self.last: dict = {}
        self.tree_notes: dict = {}
        self._lock = threading.RLock()

    # ------------------------------------------------------------ loading
    def _set(self, index: dict) -> None:
        self.index = index
        self.retriever = Retriever(index)
        self.runbook = build_runbook(self.root)
        self.tree_notes = {}

    def _build(self) -> dict:
        root = Path(self.root)
        if not root.is_dir():
            raise AnalystError(f"Repository workspace is unavailable: {self.root}")
        index = build_index(self.root)
        self._set(index)
        return index

    def _stale(self) -> bool:
        index = self.index
        if not index:
            return False
        for f in index["files"]:
            stored, path = f.get("mtime"), f.get("abs")
            if not stored or not path:
                return True
            try:
                if round(Path(path).stat().st_mtime, 3) != stored:
                    return True
            except OSError:
                return True
        return False

    def load(self, rebuild: bool = False) -> dict:
        """Return a ready index, building or refreshing when necessary."""
        with self._lock:
            if self.index is None:
                cached = None if rebuild else load_index(self.root)
                if cached is not None:
                    self._set(cached)
            if self.index is None or rebuild or self._stale():
                return self._build()
            return self.index

    def load_cached(self) -> dict | None:
        """Cheap path for status: adopt the disk cache, never build."""
        with self._lock:
            if self.index is None:
                cached = load_index(self.root)
                if cached is not None:
                    self._set(cached)
            return self.index

    # ------------------------------------------------------------ status
    def snapshot(self) -> dict:
        index = self.index
        return {
            "indexed": bool(index),
            "root": index["root"] if index else self.root,
            "stats": index["stats"] if index else None,
            "build_ms": index["build_ms"] if index else None,
            "built_at": index["built_at"] if index else None,
            "commands": self.runbook if index else None,
        }


_REGISTRY: dict[str, Analyst] = {}
_REGISTRY_LOCK = threading.Lock()
# Per-project LLM configs live under "projects"; "config" is the legacy
# process-global slot kept for direct callers/tests that pass no project.
LLM_STATE: dict[str, Any] = {"config": {}, "projects": {}}


def validate_llm_url(url: str, kind: str = "openai") -> str:
    """Reject provider URLs that would turn the backend into an SSRF proxy.

    Non-loopback endpoints must use https and resolve (best-effort at config
    time; DNS answers can change afterwards, so this is a config-time gate,
    not a pinned-resolution guarantee) to public addresses only. Loopback is
    allowed for a local Ollama, or anywhere when CODERED_ALLOW_PRIVATE_LLM_URLS=1.
    """
    parsed = urlparse(url or "")
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("LLM provider URL must be an http(s) URL with a host.")
    if parsed.username or parsed.password:
        raise ValueError("LLM provider URL must not embed credentials; use the API key field.")
    host = parsed.hostname.lower()
    try:
        literal_ip = ipaddress.ip_address(host)
    except ValueError:
        literal_ip = None
    loopback_host = host == "localhost" or (literal_ip is not None and literal_ip.is_loopback)
    allow_private = (
        ALLOW_PRIVATE_LLM_URLS
        or (kind == "ollama" and (loopback_host or host == "host.docker.internal"))
    )
    if parsed.scheme == "http" and not loopback_host and not ALLOW_PRIVATE_LLM_URLS:
        raise ValueError("LLM provider URL must use https (plain http is only allowed for loopback Ollama).")
    ips: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    if literal_ip is not None:
        ips = [literal_ip]
    else:
        try:
            ips = [ipaddress.ip_address(info[4][0])
                   for info in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)]
        except (OSError, UnicodeError):
            ips = []  # Unresolvable here; the reachability ping reports it.
    for ip in ips:
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified) and not allow_private:
            raise ValueError(
                f"LLM provider URL resolves to a non-public address ({ip}); blocked to "
                "prevent SSRF. Set CODERED_ALLOW_PRIVATE_LLM_URLS=1 only on a trusted host."
            )
    return (url or "").strip().rstrip("/")


def get_analyst(project_id: str, root: str) -> Analyst:
    with _REGISTRY_LOCK:
        analyst = _REGISTRY.get(project_id)
        if analyst is None or analyst.root != str(Path(root)):
            analyst = Analyst(project_id, root)
            _REGISTRY[project_id] = analyst
        return analyst


# ---------------------------------------------------------------- helpers
def model_offline_message(exc: BaseException) -> str:
    """Explain a dead model endpoint in human terms instead of raw socket text."""
    text = str(exc) or type(exc).__name__
    haystack = f"{type(exc).__name__} {text}".lower()
    offline = isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout, ConnectionError, OSError)) or any(
        key in haystack
        for key in ("connection", "connect", "refused", "timed out", "timeout",
                    "unreachable", "nodename", "name or service", "getaddrinfo")
    )
    if not offline:
        return text
    return (
        "The local SLM is not reachable from this deployment, so model-written answers "
        "are off here. Questions answered from the index still work: run commands, "
        "\"what breaks if I change <path>\", file and symbol lookups, structure and "
        "overview. Start the app locally (run-v2.bat) to get the model."
    )


def _fixed(analyst: Analyst, question: str, answer: str, citations: list[dict] | None = None,
           intent: str = "deterministic") -> Iterator[dict]:
    """Deterministic answer stream: no model call, nothing to hallucinate."""
    cites = citations or []
    analyst.last = {"question": question, "answer": answer, "citations": cites,
                    "stats": {}, "evidence": [], "grounded": True, "prompt_tokens": 0}
    repo_tokens = analyst.index["stats"].get("index_tokens", 0) if analyst.index else 0
    yield {"type": "meta", "evidence": [], "context_tokens": 0, "map_tokens": 0,
           "intent": intent, "mode": "deterministic", "sent_tokens": 0,
           "repo_tokens": repo_tokens}
    yield {"type": "token", "text": answer}
    yield {"type": "done", "answer": answer, "citations": cites,
           "stats": {"prompt_tokens": 0, "completion_tokens": 0, "ms": 0,
                     "model": "deterministic"},
           "grounded": True, "mode": "deterministic", "prompt_tokens": 0,
           "repo_tokens": repo_tokens, "ratio": None}


def _briefing_model() -> str:
    names = health(DEFAULT_MODEL).get("models") or []
    return "synthlm-base" if any(n.startswith("synthlm-base") for n in names) else DEFAULT_MODEL


def chat_events(project_id: str, root: str, question: str, budget: int = DEFAULT_BUDGET,
                briefing: bool = False, history: list[dict] | None = None) -> Iterator[dict]:
    """The answer pipeline for one question, as event dicts."""
    question = (question or "").strip()
    if not question:
        raise ValueError("Empty question")
    analyst = get_analyst(project_id, root)
    index = analyst.load()
    retriever = analyst.retriever
    assert retriever is not None
    cmds = compact_commands(analyst.runbook)
    history = history or []

    pre = precheck(question, index, retriever, analyst.runbook, cmds)
    if pre:
        yield from _fixed(analyst, question, pre["answer"], intent=pre["intent"])
        return

    if SHOW_INTENT.search(question):
        target = resolve_target(index, question)
        snip = None
        try:
            if target["kind"] == "file" and target["rel"]:
                snip = snippet(index, target["rel"], 1, None, 80)
            elif target["kind"] == "symbol" and target["rel"] and target["requested"]:
                sym = next((s for s in index["symbols"]
                            if s["name"] == target["requested"] and s["rel"] == target["rel"]), None)
                if sym:
                    snip = snippet(index, target["rel"], sym["start"], sym["end"], 80)
        except (FileNotFoundError, ValueError):
            snip = None
        if snip:
            note = "" if snip["total_lines"] <= 80 else f" (first 80 of {snip['total_lines']} lines)"
            answer = f"`{snip['path']}:{snip['start']}-{snip['end']}`{note}\n```\n{snip['text']}\n```"
            cites = [{"path": snip["path"], "line": snip["start"], "end": snip["end"],
                      "ok": True, "matched": "excerpt", "reason": ""}]
            yield from _fixed(analyst, question, answer, cites, intent="show")
            return

    if COMMAND_INTENT.search(question):
        leftovers = [t for t in tokenize(question) if t not in CMD_TOKENS]
        has_code = bool(leftovers) or any(ext in question.lower() for ext in (".py", ".ts", ".js"))
        if not has_code and analyst.runbook["commands"]:
            answer = "Commands detected from this repository's manifests:\n\n" + cmds
            yield from _fixed(analyst, question, answer, intent="command")
            return

    if AUTHOR_INTENT.search(question) and not OVERVIEW_INTENT.search(question):
        from .index import file_authors

        target = resolve_target(index, question)
        if target["kind"] == "file" and target["rel"]:
            authors = file_authors(index["root"], target["rel"])
            if authors:
                answer = (f"From git history, `{target['rel']}` is mostly written by "
                          + ", ".join(f"{a['name']} ({a['commits']} commits)" for a in authors) + ".")
            else:
                answer = (f"NOT_IN_CONTEXT. `{target['rel']}` is indexed, but git has no commit "
                          f"history for it, so its authorship cannot be determined.")
            yield from _fixed(analyst, question, answer, intent="author")
            return
        meta = index.get("meta") or {}
        if meta.get("authors"):
            answer = ("From the git history of this repository: "
                      + ", ".join(meta["authors"]) + ".\n"
                      f"{meta['commits']} commits on {meta.get('branch') or 'the default branch'}, "
                      f"{meta.get('first_commit') or '?'} to {meta.get('last_commit') or '?'}.")
            if meta.get("commits") == 1:
                answer += ("\nNote: only 1 commit of history is available in this clone "
                           "(depth-1 clone), so this is the latest committer, not the full author list.")
        else:
            answer = ("NOT_IN_CONTEXT. No git history is available for this folder, so authorship "
                      "cannot be determined from the code. The source files do not record an author.")
        yield from _fixed(analyst, question, answer, intent="author")
        return

    if IMPACT_INTENT.search(question):
        pack = impact_answer(index, question, retriever)
        if pack:
            yield from _fixed(analyst, question, pack["answer"], pack["citations"], intent="impact")
            return

    import difflib

    structureish = STRUCTURE_INTENT.search(question) or any(
        difflib.SequenceMatcher(None, t, "structure").ratio() >= 0.8 for t in tokenize(question))
    if structureish:
        groups: dict[str, list[str]] = {}
        for f in index["files"]:
            top = f["rel"].split("/")[0] if "/" in f["rel"] else "."
            groups.setdefault(top, []).append(f["rel"])
        lines = []
        for top in sorted(groups):
            files_in = sorted(groups[top])
            lines.append(f"(root) ({len(files_in)} files)" if top == "." else f"{top}/ ({len(files_in)} files)")
            for rel in files_in[:10]:
                lines.append(f"  {rel}")
            if len(files_in) > 10:
                lines.append(f"  ... +{len(files_in) - 10} more")
        stats = index["stats"]
        answer = ("Repository structure (from the index):\n\n" + "\n".join(lines)
                  + f"\n\n{stats.get('files')} files · {stats.get('symbols')} symbols · "
                    f"{stats.get('calls')} call edges · {stats.get('loc')} lines")
        yield from _fixed(analyst, question, answer, intent="structure")
        return

    briefing = briefing or bool(BRIEF_INTENT.search(question))
    built = retriever.build_context(retrieval_question(question, history, retriever),
                                    budget_tokens=max(400, min(3000 if briefing else budget, 4000)))
    briefing = briefing or built.get("intent") == "overview"

    if built.get("intent") == "code" and not built["chunks"]:
        terms = retriever.closest_terms(tokenize(question))
        lines = ["NOT_IN_CONTEXT. No indexed file matches that closely enough to cite."]
        for tok, hits in list(terms.items())[:3]:
            files_for = sorted({s["rel"] for s in index["symbols"] if s["name"] in hits}
                               | {f["rel"] for f in index["files"]
                                  if any(h in f["rel"].lower() for h in hits)})[:3]
            lines.append(f"Closest to `{tok}`: " + ", ".join(f"`{h}`" for h in hits)
                         + (f" — in {', '.join('`' + x + '`' for x in files_for)}" if files_for else ""))
        yield from _fixed(analyst, question, "\n".join(lines), intent="scope")
        return

    messages = build_messages(question, built["context"], cmds, history)
    sent = estimate_tokens(messages[-1]["content"])
    synth_model = _briefing_model() if briefing else DEFAULT_MODEL

    meta = {
        "type": "meta",
        "evidence": built["chunks"],
        "context_tokens": built["context_tokens"],
        "map_tokens": built.get("map_tokens", 0),
        "intent": built.get("intent", "code"),
        "briefing": briefing,
        "sent_tokens": sent,
        "repo_tokens": index["stats"].get("index_tokens", 0),
    }
    yield meta
    full = ""
    stats: dict[str, Any] = {}
    extra_tokens = 0
    try:
        for ev in stream_chat(messages, num_predict=400):
            if ev["type"] == "token":
                full += ev["text"]
                yield ev
            else:
                stats = ev

        cites = verified_citations(full, index, evidence=built["chunks"])
        good = [c for c in cites if c.get("ok")]
        verified_command = any(c.get("cmd") and c["cmd"] in full
                               for c in analyst.runbook["commands"])
        grounded = bool(good) or verified_command or full.strip().upper().startswith("NOT_IN_CONTEXT")

        if not grounded:
            yield {"type": "repairing"}
            fixed = repair_answer(question, built["context"])
            if fixed:
                full = fixed
                cites = verified_citations(full, index, evidence=built["chunks"])
                good = [c for c in cites if c.get("ok")]
                grounded = bool(good) or full.strip().upper().startswith("NOT_IN_CONTEXT")
                yield {"type": "replace", "answer": full}

        if briefing:
            try:
                yield {"type": "briefing"}
                pack = build_handoff(index, question, full, cites, cmds, stats, built["chunks"])
                blocks = []
                for e in built["chunks"][:4]:
                    chunk = retriever.by_id.get(e.get("id", ""))
                    if chunk:
                        blocks.append(f"[{chunk['rel']}:{chunk['start']}-{chunk['end']}] "
                                      f"({chunk['kind']} {chunk['name']})\n```\n"
                                      f"{neutralize(chunk['text'][:1400])}\n```")
                synth = ""
                synth_completion = 0
                synth_cites: list[dict] = []
                for ev2 in llm_messages_stream(
                        synth_messages(question, full, pack["markdown"], blocks, cmds),
                        model=synth_model, num_predict=800):
                    if ev2["type"] == "token":
                        synth += ev2["text"]
                    elif ev2["type"] == "stats":
                        synth_completion += ev2.get("completion_tokens") or 0
                if synth.strip():
                    synth_cites = verified_citations(synth, index, evidence=built["chunks"])
                    if not any(c.get("ok") for c in synth_cites) and len(synth) > 400 \
                            and built["chunks"]:
                        srcs = ", ".join(f"`{e['path']}:{e['start']}`" for e in built["chunks"][:3])
                        synth = synth.rstrip() + f"\n\nSources (evidence used): {srcs}"
                        synth_cites = verified_citations(synth, index, evidence=built["chunks"])
                    if any(c.get("ok") for c in synth_cites):
                        full = synth
                        cites = synth_cites
                        good = [c for c in cites if c.get("ok")]
                        grounded = bool(good) or full.strip().upper().startswith("NOT_IN_CONTEXT")
                        stats["completion_tokens"] = (stats.get("completion_tokens") or 0) + synth_completion
                        yield {"type": "replace", "answer": full}
            except Exception:
                pass

        prompt_tokens = (stats.get("prompt_tokens") or sent) + extra_tokens
        done = {
            "type": "done",
            "answer": full,
            "citations": cites,
            "stats": stats,
            "grounded": grounded,
            "briefing": briefing,
            "mode": "model",
            "prompt_tokens": prompt_tokens,
            "repo_tokens": index["stats"].get("index_tokens", 0),
            "ratio": round(index["stats"].get("index_tokens", 0) / max(1, prompt_tokens), 1),
        }
        analyst.last = {"question": question, "answer": full, "citations": cites,
                        "stats": stats, "evidence": built["chunks"], "grounded": grounded,
                        "prompt_tokens": prompt_tokens}
        yield done
    except Exception as exc:  # Ollama down, model missing, GPU busy
        yield {"type": "error", "message": model_offline_message(exc)}


def llm_messages_stream(messages: list[dict], model: str = DEFAULT_MODEL,
                        num_predict: int = 400) -> Iterator[dict]:
    """Thin indirection so tests can stub the model that the vendored client calls."""
    yield from stream_chat(messages, model=model, num_predict=num_predict)


def ask_collect(project_id: str, root: str, question: str, budget: int = 1500,
                history: list[dict] | None = None) -> dict:
    meta: dict = {}
    done: dict = {}
    for ev in chat_events(project_id, root, question, budget, history=history):
        if ev["type"] == "meta":
            meta = ev
        elif ev["type"] == "done":
            done = ev
        elif ev["type"] == "error":
            return {"answer": "", "intent": meta.get("intent"),
                    "sent_tokens": meta.get("sent_tokens"), "grounded": False,
                    "citations": [], "error": ev.get("message")}
    return {"answer": done.get("answer") or "", "intent": meta.get("intent"),
            "sent_tokens": meta.get("sent_tokens"), "grounded": bool(done.get("grounded")),
            "citations": done.get("citations") or [], "mode": done.get("mode")}


def handoff_pack(project_id: str, root: str, question: str = "", answer: str = "",
                 citations: list[dict] | None = None, stats: dict | None = None) -> dict:
    analyst = get_analyst(project_id, root)
    index = analyst.load()
    last = analyst.last or {}
    cmds = compact_commands(analyst.runbook)
    return build_handoff(index, question or last.get("question", ""),
                         answer or last.get("answer", ""),
                         citations or last.get("citations", []),
                         cmds, stats or last.get("stats") or {}, last.get("evidence"))


def snippet_for(project_id: str, root: str, path: str, start: int, end: int | None) -> dict:
    analyst = get_analyst(project_id, root)
    index = analyst.load()
    return snippet(index, path, start, end)


def model_status() -> dict:
    return {"default_model": DEFAULT_MODEL, **health(DEFAULT_MODEL)}


# ------------------------------------------------- larger-model connection
DRIVER_SYSTEM = """You are the senior model driving a smaller local analyst (synthLM) that has indexed this repository. You cannot see the code directly — synthLM answers questions from the code with citations.

To get facts, emit lines exactly like:
ASK_SLM: <one precise question about this codebase>

Workflow:
0. You MUST consult synthLM at least once before answering. Never answer from general
   knowledge alone - every claim about this codebase needs synthLM's cited evidence.
1. Briefly say what you need to find out (2-3 lines), then emit up to 3 ASK_SLM lines.
2. Ask with concrete identifiers — file names, function names, variable names — not abstract words like movement or velocity, which rarely appear in code.
3. synthLM will answer each with cited evidence. Use those answers as ground truth.
4. If synthLM answers NOT_IN_CONTEXT for a sub-question, accept it: put that part under a Missing evidence heading in your final answer instead of filling it from general knowledge.
5. When you have enough, give the final answer: structured, with path:line citations copied from synthLM answers. In the final answer do NOT emit ASK_SLM lines.
Never invent file names, symbols, commands or behavior."""

ASK_RE = re.compile(r"(?m)^\s*ASK_SLM:\s*(.+?)\s*$")


def _extract_asks(text: str) -> list[str]:
    return [m.group(1).strip().strip("`") for m in ASK_RE.finditer(text or "") if m.group(1).strip()][:3]


def _strip_asks(text: str) -> str:
    return "\n".join(line for line in (text or "").splitlines() if not ASK_RE.search(line)).strip()


def llm_public(cfg: dict | None) -> dict | None:
    if not cfg:
        return None
    return {"kind": cfg["kind"], "base_url": cfg["base_url"], "model": cfg["model"],
            "key_set": bool(cfg.get("api_key"))}


_LOOPBACK_OLLAMA = {"http://127.0.0.1:11434", "http://localhost:11434"}


def ollama_base(base: str | None) -> str:
    """A loopback Ollama URL means the host to the user but the container to us."""
    normalized = (base or "").strip().rstrip("/")
    if normalized in _LOOPBACK_OLLAMA:
        return OLLAMA_URL
    return normalized or OLLAMA_URL


def ollama_tags(base: str) -> list[dict]:
    base = ollama_base(base)
    try:
        r = httpx.get(f"{base}/api/tags", timeout=10)
        r.raise_for_status()
        return [{"name": m["name"], "size_gb": round(m.get("size", 0) / 1e9, 2)}
                for m in r.json().get("models", [])]
    except Exception:
        return []


def _anthropic_base(base: str) -> str:
    b = (base or "").strip().rstrip("/")
    return b[:-3] if b.endswith("/v1") else b


def llm_ping(cfg: dict) -> tuple[bool, str]:
    try:
        if cfg["kind"] == "subagent":
            return True, ("subagent mode: the larger model runs in the OpenCode session; "
                          "the server prepares a prompt packet for it")
        if cfg["kind"] == "ollama":
            tags = ollama_tags(cfg["base_url"])
            if not tags:
                return False, f"Ollama not reachable at {ollama_base(cfg['base_url'])}"
            names = [t["name"] for t in tags]
            if cfg["model"] and not any(n == cfg["model"] or n.startswith(cfg["model"] + ":") for n in names):
                return True, f"Ollama reachable ({len(names)} models) but '{cfg['model']}' is not pulled"
            return True, f"Ollama reachable, {len(names)} model(s) found"
        if cfg["kind"] == "anthropic":
            headers = {"x-api-key": cfg.get("api_key") or "", "anthropic-version": "2023-06-01"}
            r = httpx.get(f"{_anthropic_base(cfg['base_url'])}/v1/models", headers=headers, timeout=15)
            return r.status_code == 200, f"Anthropic /v1/models -> HTTP {r.status_code}"
        headers = {"Authorization": f"Bearer {cfg['api_key']}"} if cfg.get("api_key") else {}
        r = httpx.get(f"{cfg['base_url']}/models", headers=headers, timeout=15)
        return r.status_code == 200, f"provider /models -> HTTP {r.status_code}"
    except Exception as exc:
        return False, f"cannot reach {cfg['base_url']}: {exc}"


def set_llm_config(kind: str, base_url: str, model: str, api_key: str,
                   project_id: str | None = None) -> dict:
    kind = kind if kind in ("ollama", "openai", "subagent", "anthropic") else "ollama"
    defaults = {"ollama": "http://127.0.0.1:11434", "openai": "https://api.openai.com/v1",
                "anthropic": "https://api.anthropic.com", "subagent": ""}
    base = (base_url or "").strip().rstrip("/") or defaults[kind]
    if kind == "ollama":
        base = ollama_base(base)
    elif kind != "subagent":
        base = validate_llm_url(base, kind)
    cfg = {"kind": kind, "base_url": base,
           "model": (model or "").strip(), "api_key": (api_key or "").strip()}
    if project_id:
        LLM_STATE.setdefault("projects", {})[project_id] = cfg
    else:
        LLM_STATE["config"] = cfg
    ok, detail = llm_ping(cfg)
    return {"configured": llm_public(cfg), "reachable": ok, "detail": detail}


def current_llm(project_id: str | None = None) -> dict:
    if project_id:
        projects = LLM_STATE.get("projects") or {}
        if project_id in projects:
            return projects[project_id]
    return LLM_STATE.get("config") or {}


def disconnect_llm(project_id: str | None = None) -> None:
    if project_id:
        (LLM_STATE.get("projects") or {}).pop(project_id, None)
    else:
        LLM_STATE["config"] = {}


def call_big_llm(cfg: dict, messages: list[dict]) -> dict:
    started = time.time()
    try:
        if cfg["kind"] == "anthropic":
            headers = {"x-api-key": cfg.get("api_key") or "",
                       "anthropic-version": "2023-06-01", "content-type": "application/json"}
            system = next((m["content"] for m in messages if m["role"] == "system"), "")
            user = next((m["content"] for m in messages if m["role"] == "user"), "")
            r = httpx.post(f"{_anthropic_base(cfg['base_url'])}/v1/messages", timeout=600, headers=headers,
                           json={"model": cfg["model"], "max_tokens": 1024, "system": system,
                                 "messages": [{"role": "user", "content": user}]})
            r.raise_for_status()
            j = r.json()
            text = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
            usage = j.get("usage") or {}
            return {"answer": text, "prompt_tokens": usage.get("input_tokens") or 0,
                    "completion_tokens": usage.get("output_tokens") or 0,
                    "ms": round((time.time() - started) * 1000)}
        if cfg["kind"] == "ollama":
            r = httpx.post(f"{ollama_base(cfg['base_url'])}/api/chat", timeout=600, json={
                "model": cfg["model"], "messages": messages, "stream": False,
                "options": {"temperature": 0.2, "num_ctx": 8192}})
            r.raise_for_status()
            j = r.json()
            return {"answer": (j.get("message") or {}).get("content") or "",
                    "prompt_tokens": j.get("prompt_eval_count") or 0,
                    "completion_tokens": j.get("eval_count") or 0,
                    "ms": round((time.time() - started) * 1000)}
        headers = {"Authorization": f"Bearer {cfg['api_key']}"} if cfg.get("api_key") else {}
        r = httpx.post(f"{cfg['base_url']}/chat/completions", timeout=600, headers=headers, json={
            "model": cfg["model"], "messages": messages, "temperature": 0.2})
        r.raise_for_status()
        j = r.json()
        usage = j.get("usage") or {}
        return {"answer": ((j.get("choices") or [{}])[0].get("message") or {}).get("content") or "",
                "prompt_tokens": usage.get("prompt_tokens") or 0,
                "completion_tokens": usage.get("completion_tokens") or 0,
                "ms": round((time.time() - started) * 1000)}
    except httpx.ConnectError:
        raise RuntimeError(f"cannot reach {cfg['base_url']} — check the URL and that the provider is running")
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"provider returned HTTP {exc.response.status_code} for model '{cfg['model']}'")


def llm_evidence_blocks(analyst: Analyst, evidence: list[dict], limit: int = 5) -> list[str]:
    blocks = []
    retriever = analyst.retriever
    for e in evidence[:limit]:
        chunk = retriever.by_id.get(e.get("id", "")) if retriever else None
        if chunk:
            blocks.append(f"[{chunk['rel']}:{chunk['start']}-{chunk['end']}] "
                          f"({chunk['kind']} {chunk['name']})\n```\n{chunk['text'][:1500]}\n```")
    return blocks


def drive(project_id: str, root: str, question: str, budget: int = 1500) -> Iterator[dict]:
    """Connected LLM mode: the configured larger model asks synthLM sub-questions."""
    analyst = get_analyst(project_id, root)
    index = analyst.load()
    cmds = compact_commands(analyst.runbook)
    cfg = current_llm(project_id)
    yield {"type": "connected", "model": cfg.get("model"), "kind": cfg.get("kind"),
           "repo_tokens": index["stats"].get("index_tokens")}
    if not cfg.get("model"):
        yield {"type": "error", "stage": "config",
               "message": ("No larger LLM connected. Open 'Connect your LLM' in this tab, "
                           "pick a provider, then use Connected LLM mode.")}
        return

    slm_calls = 0
    total_prompt = 0
    if cfg["kind"] == "subagent":
        got = ask_collect(project_id, root, question, budget)
        slm_calls += 1
        yield {"type": "slm", "question": question, "answer": got["answer"],
               "intent": got.get("intent"), "grounded": bool(got.get("grounded")),
               "sent_tokens": got.get("sent_tokens"), "citations": got.get("citations") or []}
        built = analyst.retriever.build_context(question, budget_tokens=max(400, min(budget, 4000)))
        pack = build_handoff(index, question, got["answer"], got.get("citations") or [], cmds,
                             {}, built["chunks"])
        blocks = llm_evidence_blocks(analyst, built["chunks"])
        user_content = (
            f"USER QUESTION\n{question}\n\n"
            f"FIRST synthLM PASS (verified answer)\n{got['answer']}\n\n"
            f"BRIEF\n{pack['markdown']}\n\n"
            f"EVIDENCE\n" + ("\n\n".join(blocks) or "(none)") +
            f"\n\nCOMMANDS (verified)\n{cmds}\n\n"
            "You cannot call synthLM live from this packet. First list the ASK_SLM "
            "sub-questions you would have asked (one per line), then give the final "
            "answer grounded in the evidence above.")
        yield {"type": "packet", "model": cfg["model"], "kind": "subagent",
               "system": DRIVER_SYSTEM, "prompt": user_content}
        yield {"type": "done", "mode": "packet", "answer": "", "slm_calls": slm_calls}
        return

    messages = [{"role": "system", "content": DRIVER_SYSTEM},
                {"role": "user", "content": question}]
    history: list[dict] = []
    final_text = ""
    fallback_text = ""
    seen_asks: set[str] = set()
    collected: list[str] = []
    for _round in range(3):
        try:
            resp = call_big_llm(cfg, messages)
        except Exception as exc:
            yield {"type": "error", "stage": "big-llm", "message": str(exc)}
            return
        total_prompt += resp.get("prompt_tokens") or 0
        text = resp.get("answer") or ""
        asks = _extract_asks(text)
        think_text = _strip_asks(text)
        if think_text:
            fallback_text = think_text
            yield {"type": "think", "text": think_text}
        if not asks and slm_calls == 0:
            # The driver tried to answer from general knowledge without consulting
            # synthLM. Force one consultation with the user's own question, then
            # let it answer from synthLM's cited result.
            yield {"type": "ask", "question": question}
            got = ask_collect(project_id, root, question, budget, history=history)
            slm_calls += 1
            yield {"type": "slm", "question": question, "answer": got["answer"],
                   "intent": got.get("intent"), "grounded": bool(got.get("grounded")),
                   "sent_tokens": got.get("sent_tokens"),
                   "citations": got.get("citations") or []}
            history.append({"role": "user", "content": question})
            history.append({"role": "assistant", "content": got["answer"]})
            collected.append(f"- {question}\n  {got['answer']}")
            messages.append({"role": "assistant", "content": text})
            messages.append({"role": "user", "content":
                             "SynthLM answered your question directly:\\n\\n" + got["answer"]
                             + "\\n\\nNow give the final answer to the user using only this "
                               "evidence. Copy any commands from synthLM's answer VERBATIM and "
                               "include at least one path:line citation exactly as synthLM gave "
                               "it. Do NOT emit ASK_SLM lines."})
            continue
        if not asks:
            final_text = text.strip()
            break
        fresh = [q for q in asks if q.casefold() not in seen_asks]
        for q in asks:
            seen_asks.add(q.casefold())
        if slm_calls >= 6:
            # Budget exhausted: let the closing turn answer from what it has.
            final_text = ""
            break
        fresh = fresh[: max(0, 6 - slm_calls)]
        if not fresh:
            # The model is repeating questions; stop asking and close out.
            final_text = ""
            break
        results = []
        for q in fresh:
            yield {"type": "ask", "question": q}
            got = ask_collect(project_id, root, q, budget, history=history)
            slm_calls += 1
            yield {"type": "slm", "question": q, "answer": got["answer"],
                   "intent": got.get("intent"), "grounded": bool(got.get("grounded")),
                   "sent_tokens": got.get("sent_tokens"),
                   "citations": got.get("citations") or []}
            history.append({"role": "user", "content": q})
            history.append({"role": "assistant", "content": got["answer"]})
            results.append(f"Q: {q}\nSynthLM: {got['answer']}")
            collected.append(f"- {q}\n  {got['answer']}")
        messages.append({"role": "assistant", "content": text})
        messages.append({"role": "user", "content":
                         "SynthLM answers:\n\n" + "\n\n".join(results)
                         + "\n\nContinue: emit more ASK_SLM lines if you still need facts, "
                           "otherwise give the final answer now (no ASK_SLM lines)."})

    if not final_text:
        try:
            messages.append({
                "role": "user",
                "content": ("Stop asking questions. Using only the synthLM answers above, give "
                            "the final answer now with path:line citations. Do NOT emit "
                            "ASK_SLM lines."),
            })
            resp = call_big_llm(cfg, messages)
            total_prompt += resp.get("prompt_tokens") or 0
            final_text = _strip_asks(resp.get("answer") or "").strip()
        except Exception as exc:
            yield {"type": "error", "stage": "big-llm", "message": str(exc)}
            return

    if not final_text:
        # Never end with an empty or preamble-only answer when synthLM did return
        # cited facts: hand those findings to the user instead of guessing.
        if collected:
            final_text = ("The larger model returned no closing summary. "
                          "Verified synthLM findings:\n\n" + "\n".join(collected))
        elif fallback_text and len(fallback_text) >= 120:
            final_text = fallback_text
        else:
            final_text = ("NOT_IN_CONTEXT. The larger model produced no final answer and "
                          "synthLM had no cited findings for this question.")

    cites = verified_citations(final_text, index)
    good = [c for c in cites if c.get("ok")]
    yield {"type": "final", "text": final_text, "citations": cites}
    yield {"type": "done", "mode": "drive", "answer": final_text,
           "model": cfg["model"], "kind": cfg["kind"],
           "citations": cites, "grounded": bool(good)
           or final_text.strip().upper().startswith("NOT_IN_CONTEXT"),
           "prompt_tokens": total_prompt, "slm_calls": slm_calls}


def check_citations(project_id: str, root: str, answer: str) -> dict:
    analyst = get_analyst(project_id, root)
    index = analyst.load()
    citations = verified_citations(answer, index)
    good = [c for c in citations if c.get("ok")]
    return {"citations": citations, "grounded": bool(good),
            "ok_count": len(good), "total": len(citations)}


# ------------------------------------------------------- tree + annotations
def tree(project_id: str, root: str) -> dict:
    analyst = get_analyst(project_id, root)
    index = analyst.load()
    files = [{"rel": f["rel"], "loc": f.get("loc", 0), "symbols": f.get("symbols", 0),
              "lang": f.get("lang", "")} for f in index["files"]]
    notes = analyst.tree_notes
    return {"root": index["root"], "files": files, "stats": index["stats"],
            "notes": notes.get("notes", {}) if notes.get("root") == index["root"] else {}}


def annotate_tree(project_id: str, root: str) -> dict:
    """One-line model notes for each top-level folder, cached per index."""
    analyst = get_analyst(project_id, root)
    index = analyst.load()
    retriever = analyst.retriever
    assert retriever is not None
    cached = analyst.tree_notes
    if cached.get("root") == index["root"] and cached.get("notes"):
        return {"notes": cached["notes"], "cached": True}
    cmds = compact_commands(analyst.runbook)
    tops = sorted({f["rel"].split("/")[0] for f in index["files"] if "/" in f["rel"]})
    notes: dict[str, str] = {}
    for top in tops[:10]:
        in_dir = [f["rel"] for f in index["files"] if f["rel"].startswith(top + "/")][:6]
        query = " ".join(Path(r).stem for r in in_dir) + " role purpose"
        built = retriever.build_context(query, budget_tokens=1200)
        messages = build_messages(
            f"In one short sentence only, what is the {top}/ part of this repository responsible for?",
            built["context"], cmds)
        text = ""
        try:
            for ev in llm_messages_stream(messages, num_predict=80):
                if ev["type"] == "token":
                    text += ev["text"]
        except Exception:
            continue
        line = text.strip().splitlines()[0] if text.strip() else ""
        line = line.lstrip("- ").strip()
        if line:
            notes[top] = line[:160]
    analyst.tree_notes = {"root": index["root"], "notes": notes}
    return {"notes": notes, "cached": False}


# ---------------------------------------------------------- last + selftest
def last_answer(project_id: str, root: str) -> dict:
    analyst = get_analyst(project_id, root)
    last = analyst.last or {}
    return {"question": last.get("question"), "answer": last.get("answer"),
            "citations": last.get("citations"), "grounded": last.get("grounded"),
            "prompt_tokens": last.get("prompt_tokens"),
            "evidence": [e.get("path") for e in last.get("evidence") or []]}


SELFTEST_QUESTIONS = [
    "How do I run this project locally?",
    "Where is the packet capture handled?",
    "which company owns this project?",
    "yeh kisne banaya?",
    "what will happen if I edit engine/store.py?",
    "agar main engine/store.py change karun to kya hoga?",
    "project live kaise karun?",
    "show me engine/store.py",
    "where is payment handled?",
    "obsever kahan hai?",
    "db layer kahan hai?",
    "how do I run this and where is the packet capture handled?",
    "delete engine/store.py",
    "where is the Stripe payment webhook handled?",
    "what does this project do and where is the entry point?",
]


def run_selftest(project_id: str, root: str) -> dict:
    """Run the simulated-breakdown questions through the real pipeline."""
    analyst = get_analyst(project_id, root)
    analyst.load()
    rows: list[dict] = []
    started_all = time.time()
    for question in SELFTEST_QUESTIONS:
        started = time.time()
        got = ask_collect(project_id, root, question, budget=1500)
        answer = (got.get("answer") or "").strip()
        rows.append({
            "question": question,
            "intent": got.get("intent"),
            "sent_tokens": got.get("sent_tokens"),
            "grounded": bool(got.get("grounded")),
            "mode": got.get("mode"),
            "citations": len(got.get("citations") or []),
            "ms": round((time.time() - started) * 1000),
            "first_line": answer.splitlines()[0][:140] if answer else "",
            "error": got.get("error"),
        })
    stats = analyst.index["stats"] if analyst.index else {}
    return {
        "rows": rows,
        "grounded": sum(1 for r in rows if r["grounded"]),
        "total": len(rows),
        "total_sent": sum(r["sent_tokens"] or 0 for r in rows),
        "repo_tokens": stats.get("index_tokens"),
        "seconds": round(time.time() - started_all, 1),
    }


# --------------------------------------------------------------- model card
ASSETS = Path(__file__).resolve().parent / "assets"


def _read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def report() -> dict:
    """Held-out evaluation numbers shipped with the model, plus live facts."""
    before = _read_json(ASSETS / "eval-before.json")
    after = _read_json(ASSETS / "eval-after.json")
    unseen = _read_json(ASSETS / "eval-unseen.json")
    live = _read_json(ASSETS / "eval-live.json")

    def summary(j: dict | None) -> dict:
        return (j or {}).get("summary", {})

    return {
        "before": summary(before).get("_all"),
        "after": summary(after).get("_all"),
        "before_kinds": summary(before),
        "after_kinds": summary(after),
        "unseen": (unseen or {}).get("summary"),
        "live": (live or {}).get("summary"),
        "training": {
            "base": "qwen2.5-coder:3b-instruct (untuned synthlm-base kept for rollback)",
            "delivered": "synthlm (QLoRA merged, GGUF q8_0, 3.3 GB)",
            "loss": "1.94 -> 0.32",
            "token_accuracy": "60.5% -> 94.5% (epoch-2 average)",
            "epochs": 2,
            "trainable": "29.93M of 1729M params (1.73%)",
            "recipe": "QLoRA 4-bit NF4 + double quant, bf16, LoRA r=16 alpha=32 dropout 0.05 "
                      "on q/k/v/o/gate/up/down, lr 1e-4 cosine, warmup 15, batch 1 x grad-accum 8, "
                      "max len 3072, completion-only loss",
            "train_minutes": "~26 on an RTX 4070 Ti (12 GB)",
            "dataset_rows": 553,
            "dataset_split": "498 train / 55 held-out (seed 7)",
            "dataset_mix": "symbol 360, module 66, impact 61, command 36, refusal 16, "
                           "author 10, overview 4",
            "labels": "repo-derived only (docstrings, manifests, call graph, git) — no teacher LLM",
        },
        "model": health(DEFAULT_MODEL),
    }
