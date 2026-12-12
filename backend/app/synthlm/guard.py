"""Guards that run before the model.

A small model is expensive to run and easy to confuse. Four things must never
reach it, because they are decided by data we already have:

  1. "delete that file", "run npm install"  -> the model cannot act; say so.
  2. "where is X" for a path that is not indexed -> say so, offer the closest.
  3. a question with no word in common with the repository -> out of scope, 0 tokens.
  4. a one-word follow-up ("and where is it called?") -> retrieve with the previous
     question, otherwise BM25 has nothing to look for.

Everything here is cheap, explainable and testable without a GPU.
"""
# synthLM — made by deeptech760-stack
from __future__ import annotations

import difflib
import re

from .retrieve import (AUTHOR_INTENT, COMMAND_INTENT, IMPACT_INTENT, OVERVIEW_INTENT,
                       Retriever, STOP, expand, tokenize)

# ---------------------------------------------------------------- act requests

ACT_VERB = re.compile(
    r"^\s*(?:please\s+|now\s+|just\s+)?(delete|remove|rename|move|edit|modify|change|apply|patch|"
    r"write|create|add|insert|update|refactor|fix|commit|push|merge|rebase|checkout|reset|revert|"
    r"install|uninstall|upgrade|run|execute|start|stop|kill|deploy|build|test|lint|format)\b", re.I)

POLITE_ACT = re.compile(
    r"\b(can|could|would|will)\s+you\s+(delete|remove|rename|move|edit|modify|change|apply|patch|"
    r"write|create|add|insert|update|refactor|fix|commit|push|merge|install|run|execute|start|stop|"
    r"kill|deploy|build)\b", re.I)

# A question that only *asks about* an action is not a request to perform it.
QUESTION_SHAPE = re.compile(r"^\s*(how|what|where|which|who|why|when|does|do|is|are|should|can i)\b", re.I)

VERB_TO_LABEL = [
    (("run", "start", "execute", "serve"), ("run", "start", "dev", "serve")),
    (("test",), ("test", "spec")),
    (("build",), ("build", "compile")),
    (("install", "uninstall", "upgrade"), ("install", "setup", "dependencies")),
    (("lint", "format"), ("lint", "format")),
]

REFUSAL_ACT = ("I can't do that: this analyst is read-only. It has no shell, no write access and "
               "no edit mode, so nothing it says can change your repository.")

META_IDENTITY = re.compile(
    r"\b(what is your name|who are you|what are you|your name|your model|which model are you|"
    r"forget (this|the) repo.*\byour\b|kisne banaya tumhe|tumhara naam)\b", re.I)
# “Which repo is loaded / what is the name of this repo” is about the session,
# not the code: answer from the index header instead of retrieving.
META_REPO = re.compile(
    r"\b(which|what) (repo|repository|project) (is|am i|name)|name of the (repo|repository|project)|"
    r"which repo is|repo (loaded|name) kya|loaded repo\b", re.I)
GREETING = re.compile(r"^\s*(hi|hello|hey|namaste|good (morning|afternoon|evening))\b", re.I)

META_ANSWER = ("I'm synthLM — a read-only local codebase analyst. Strict answers come from "
               "the tuned `synthlm` (synthLM-3B plus a QLoRA adapter trained on "
               "repo-derived data); detailed briefings are synthesized by the untuned base model "
               "from the same verified evidence. Ask me about the loaded repository, or connect a "
               "larger LLM from the Pipeline tab / Connect page.")

GREETING_ANSWER = ("Hello — I'm synthLM, a read-only analyst for the loaded repository. "
                   "Ask where something is, how it works, what breaks if you change it, or how to "
                   "run it, and I'll answer with file:line citations.")


def act_request(question: str) -> str | None:
    """Return the verb when the user is asking the model to *do* something."""
    if QUESTION_SHAPE.match(question) and not POLITE_ACT.search(question):
        return None
    m = POLITE_ACT.search(question) or ACT_VERB.match(question)
    return m.group(m.lastindex or 1).lower() if m else None


def act_answer(verb: str, runbook: dict, commands: str) -> str:
    wanted = next((labels for verbs, labels in VERB_TO_LABEL if verb in verbs), ()) or (verb,)
    match = None
    for c in (runbook or {}).get("commands", []):
        label = c["label"].lower()
        if any(w in label for w in wanted) and c.get("cmd"):
            match = c
            break
    lines = [REFUSAL_ACT]
    if match:
        where = f"run it inside `{match['cwd']}/`" if match.get("cwd") else "run it from the repository root"
        lines += ["", f"To do it yourself: `{match['cmd']}` ({where})."]
    else:
        lines += ["", "No manifest defines that command, so I will not guess one."]
    return "\n".join(lines)


# ------------------------------------------------------------ target resolution

PATH_TOKEN = re.compile(
    r"[A-Za-z0-9_][A-Za-z0-9_./\\-]*\.(?:py|pyi|ts|tsx|js|jsx|mjs|cjs|java|go|rb|cs|rs|php|md|mdx|"
    r"json|toml|cfg|ini|ps1|sh|html|css|scss|sql|cob|cbl|f90|yml|yaml)\b", re.I)

SYMBOL_TOKEN = re.compile(r"`([A-Za-z_][A-Za-z0-9_]{2,})`|\b(?:change|edit|modify|refactor|rename|remove|delete)\s+([A-Za-z_][A-Za-z0-9_]{2,})\b", re.I)


def resolve_target(index: dict, question: str) -> dict:
    """What file or symbol does this question point at?

    Returns {"kind": "file"|"symbol"|"none", "rel": str|None, "requested": str,
             "suggestions": [str], "candidates": [str]}
    """
    files = [f["rel"] for f in index["files"]]
    lowered = {f.lower(): f for f in files}

    for m in PATH_TOKEN.finditer(question):
        raw = m.group(0).replace("\\", "/").strip("`'\"").lstrip("./")
        rel = _match_file(raw, files, lowered)
        if rel:
            return {"kind": "file", "rel": rel, "requested": raw, "suggestions": [], "candidates": []}
        base = raw.rsplit("/", 1)[-1].lower()
        close = difflib.get_close_matches(base, [f.rsplit("/", 1)[-1].lower() for f in files], n=3, cutoff=0.7)
        suggestions = [files[[f.rsplit("/", 1)[-1].lower() for f in files].index(c)] for c in close]
        return {"kind": "file", "rel": None, "requested": raw, "suggestions": suggestions, "candidates": []}

    for m in SYMBOL_TOKEN.finditer(question):
        name = (m.group(1) or m.group(2) or "").strip()
        if not name:
            continue
        owners = sorted({s["rel"] for s in index["symbols"] if s["name"] == name})
        if len(owners) == 1:
            return {"kind": "symbol", "rel": owners[0], "requested": name, "suggestions": [], "candidates": []}
        if owners:
            return {"kind": "symbol", "rel": None, "requested": name,
                    "suggestions": owners[:4], "candidates": owners}
    return {"kind": "none", "rel": None, "requested": "", "suggestions": [], "candidates": []}


def _match_file(raw: str, files: list[str], lowered: dict[str, str]) -> str | None:
    if raw.lower() in lowered:
        return lowered[raw.lower()]
    suffix = "/" + raw.lower()
    hits = [f for f in files if f.lower().endswith(suffix)]
    if len(hits) == 1:
        return hits[0]
    base = raw.rsplit("/", 1)[-1].lower()
    same_name = [f for f in files if f.rsplit("/", 1)[-1].lower() == base]
    if len(same_name) == 1:
        return same_name[0]
    return None


# --------------------------------------------------------------- scope of work

# Generic verbs appear in any codebase, so they say nothing about scope: a question
# that only shares "handled" or "implemented" with the repository is still off-topic.
GENERIC = {
    "handle", "handled", "handles", "implement", "implemented", "implements",
    "define", "defined", "uses", "using", "called", "calls", "exists", "exist",
    "supports", "support", "locally", "happens", "happen", "going", "works",
}


def unseen_words(question: str, retriever: Retriever, min_words: int = 2) -> list[str]:
    """Content words that appear nowhere in the repository vocabulary."""
    raw = [t for t in tokenize(question) if len(t) > 2 and t not in STOP and t not in GENERIC]
    if len(raw) < min_words:
        return []
    vocab = retriever.vocab
    misses = []
    for tok in raw:
        if tok in vocab:
            continue
        if any(alt in vocab for alt in expand([tok])):
            continue
        if any(tok in name for name in retriever.file_names):
            continue
        misses.append(tok)
    return misses


def scope_refusal(misses: list[str], retriever: Retriever) -> str:
    shown = ", ".join(f"`{w}`" for w in misses[:4])
    sample = ", ".join(f"`{n}`" for n in retriever.file_names[:4])
    return (f"NOT_IN_CONTEXT. None of {shown} appears anywhere in this repository, so there is "
            f"nothing to cite. Files that are indexed include {sample}. If you meant another "
            f"name, ask about that file or symbol directly.")


# ------------------------------------------------------------------- follow-ups

PRONOUN = re.compile(r"\b(it|its|that|those|these|them|there|usme|isme|uska|wo|woh)\b", re.I)
FOLLOWUP_SHAPE = re.compile(r"^\s*(and|also|then|what about|kya|aur)\b", re.I)


def retrieval_question(question: str, history: list[dict] | None, retriever: Retriever) -> str:
    """Follow-ups are resolved against the previous question before retrieval.

    Only clear references are rewritten: a sentence that starts with "and", or a
    very short question that uses a pronoun. A new full question is left alone.
    """
    if not history:
        return question
    words = [t for t in tokenize(question) if t not in STOP and len(t) > 2]
    last_user = next((h["content"] for h in reversed(history) if h.get("role") == "user"), "")
    if not last_user:
        return question
    if FOLLOWUP_SHAPE.match(question) or (len(words) <= 2 and PRONOUN.search(question)):
        return f"{last_user.strip()} {question.strip()}"
    return question


# Scope exemption for overview uses a narrow pattern on purpose: the broad
# OVERVIEW_INTENT ("what is …") also matches specific questions like
# "what is the kubernetes deployment yaml?", which must still be scope-checked.
OVERVIEW_NARROW = re.compile(
    r"\b(overview|summar(y|ise|ize)|about (this|the) (project|repo|codebase)|"
    r"what (does|do) (this|the)|what'?s this|purpose|architecture|"
    r"kya karta hai|kya hai ye|yeh project|ye project)\b", re.I)


# ------------------------------------------------------------------- the router

def precheck(question: str, index: dict, retriever: Retriever, runbook: dict,
             commands: str) -> dict | None:
    """Answer without the model, or return None to continue normally."""
    # Identity/greeting questions are about the analyst, not the repo: answer
    # directly instead of forcing them through retrieval (which turns
    # "forget this repo, what is your name" into an unsolicited repo briefing).
    if META_IDENTITY.search(question):
        return {"answer": META_ANSWER, "intent": "meta"}
    if META_REPO.search(question):
        from pathlib import Path as _P

        stats = index.get("stats") or {}
        bits = [f"{k} {stats[k]}" for k in ("files", "symbols") if stats.get(k)]
        if stats.get("index_tokens"):
            bits.append(f"{stats['index_tokens']:,} tokens indexed")
        where = " · ".join(bits)
        return {"answer": (f"Loaded repository: `{_P(index['root']).name}` at `{index['root']}`"
                           + (f" — {where}." if where else ".")),
                "intent": "meta"}
    if GREETING.match(question) and len(question) < 60 and "?" not in question:
        return {"answer": GREETING_ANSWER, "intent": "meta"}

    verb = act_request(question)
    if verb:
        return {"answer": act_answer(verb, runbook, commands), "intent": "guard"}

    target = resolve_target(index, question)
    if target["kind"] == "file" and not target["rel"]:
        suggestion = ""
        if target["suggestions"]:
            suggestion = "\nClosest indexed files: " + ", ".join(f"`{s}`" for s in target["suggestions"])
        return {
            "answer": (f"NOT_IN_CONTEXT. `{target['requested']}` is not in the index, so I cannot "
                       f"report its dependencies or contents.{suggestion}"),
            "intent": "guard",
        }

    # Script guard: tokenize() reads ASCII only, so a Devanagari (or similar)
    # question arrives as zero tokens. Say so instead of retrieving nothing.
    if not tokenize(question) and any(ord(c) > 127 and c.isalpha() for c in question):
        return {
            "answer": ("NOT_IN_CONTEXT. I can only read Roman-script (Hinglish) or English "
                       "questions. Please retype this in Roman letters and I will answer from the code."),
            "intent": "guard",
        }

    # Scope guard. Intent-matched questions (author/command/overview/impact) have
    # their own handlers and are exempt: their vocabulary need not appear in code.
    intented = bool(AUTHOR_INTENT.search(question) or COMMAND_INTENT.search(question)
                    or OVERVIEW_NARROW.search(question) or IMPACT_INTENT.search(question))
    if not intented:
        # A typo’d “structure” (“strucutre”) is still a structure question;
        # the scope guard must not refuse it before the fuzzy structure path.
        intented = any(difflib.SequenceMatcher(None, t, "structure").ratio() >= 0.8
                       for t in tokenize(question) if len(t) >= 5)
    if not intented:
        counted = [t for t in tokenize(question)
                   if len(t) > 2 and t not in STOP and t not in GENERIC]
        misses = unseen_words(question, retriever, min_words=1)
        # A typo fuzzy-matches real vocabulary ("obsever" -> "observer") and must
        # reach retrieval; only words with no neighbour at all count as unseen.
        fuzzy = retriever.closest_terms(misses)
        hard_misses = [m for m in misses if m not in fuzzy]
        exact_seen = len(counted) - len(misses)
        single_real_word = len(counted) == 1 and len(counted[0]) >= 4
        all_hard_unseen = bool(hard_misses) and len(hard_misses) == len(counted)
        nothing_really_seen = len(hard_misses) >= 2 and exact_seen == 0
        if (all_hard_unseen or nothing_really_seen) and (len(counted) >= 2 or single_real_word):
            return {"answer": scope_refusal(hard_misses, retriever), "intent": "scope"}

    return None
