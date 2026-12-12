"""Vendored synthLM analyst (read-only, local SLM) for the CodeAtlas backend.

Source project: E:\\claude-lab\\codered, made by deeptech760-stack.
Kept as a self-contained package on purpose: only a repository root goes in, and
nothing here imports the analyzer, graph engine or project intelligence.
"""
from .service import (  # noqa: F401
    AnalystError,
    annotate_tree,
    chat_events,
    check_citations,
    current_llm,
    drive,
    get_analyst,
    handoff_pack,
    last_answer,
    model_status,
    ollama_tags,
    report,
    run_selftest,
    set_llm_config,
    snippet_for,
    tree,
)

__all__ = [
    "AnalystError",
    "annotate_tree",
    "chat_events",
    "check_citations",
    "current_llm",
    "drive",
    "get_analyst",
    "handoff_pack",
    "last_answer",
    "model_status",
    "ollama_tags",
    "report",
    "run_selftest",
    "set_llm_config",
    "snippet_for",
    "tree",
]
