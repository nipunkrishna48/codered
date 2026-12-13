"""HTTP surface for the SynthLM analyst, scoped to a platform project.

All routes hang off the project the workspace already analysed, so importing a
repository here and importing it on the main screen index the same files.
"""
from __future__ import annotations

import json
from typing import Any, Iterator

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.database import get_project
from app.synthlm import service

router = APIRouter(prefix="/api/projects/{project_id}/synthlm", tags=["synthlm"])


class IndexRequest(BaseModel):
    rebuild: bool = False


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    budget: int = Field(default=1300, ge=400, le=4000)
    briefing: bool = False
    history: list[dict] = Field(default_factory=list)


class HandoffRequest(BaseModel):
    question: str = ""
    answer: str = ""
    citations: list[dict] = Field(default_factory=list)
    stats: dict = Field(default_factory=dict)


class LlmConfigRequest(BaseModel):
    kind: str = "ollama"
    base_url: str = ""
    model: str = ""
    api_key: str = ""


class DiscoverRequest(BaseModel):
    kind: str = "openai"
    base_url: str = ""
    api_key: str = ""


class CheckRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=8000)


def _root(project_id: str) -> str:
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found.")
    root = project.get("root_path")
    if not root:
        raise HTTPException(409, "Project has no repository workspace.")
    return str(root)


def _json_lines(events: Iterator[dict]) -> Iterator[str]:
    for event in events:
        yield json.dumps(event, default=str) + "\n"


def _stream(events: Iterator[dict]) -> StreamingResponse:
    return StreamingResponse(_json_lines(events), media_type="application/x-ndjson")


@router.get("/state")
def synthlm_state(project_id: str) -> dict[str, Any]:
    root = _root(project_id)
    analyst = service.get_analyst(project_id, root)
    snapshot = analyst.snapshot()
    if not snapshot["indexed"]:
        # Cheap path: adopt the disk cache if the project was indexed before.
        analyst.load_cached()
        snapshot = analyst.snapshot()
    return {
        "project_id": project_id,
        **snapshot,
        "model": service.model_status(),
        "llm": service.llm_public(service.current_llm(project_id)),
    }


@router.post("/index")
def synthlm_index(project_id: str, payload: IndexRequest | None = None) -> dict[str, Any]:
    root = _root(project_id)
    analyst = service.get_analyst(project_id, root)
    try:
        analyst.load(rebuild=bool(payload and payload.rebuild))
    except service.AnalystError as exc:
        raise HTTPException(409, str(exc))
    return {**analyst.snapshot(), "project_id": project_id,
            "model": service.model_status()}


@router.post("/chat")
def synthlm_chat(project_id: str, payload: ChatRequest) -> StreamingResponse:
    root = _root(project_id)
    history = [
        {"role": m.get("role", "user"), "content": str(m.get("content", ""))[:1500]}
        for m in payload.history[-6:]
        if m.get("role") in ("user", "assistant")
    ]
    events = service.chat_events(project_id, root, payload.question, budget=payload.budget,
                                 briefing=payload.briefing, history=history)
    return _stream(events)


@router.get("/snippet")
def synthlm_snippet(project_id: str, file_path: str = Query(min_length=1),
                    start: int = Query(default=1, ge=1),
                    end: int | None = Query(default=None, ge=1)) -> dict[str, Any]:
    # Not named "path": Vercel's /api rewrite injects ?path=<route>, which
    # FastAPI would otherwise read instead of the caller's file path.
    root = _root(project_id)
    try:
        return service.snippet_for(project_id, root, file_path, start, end)
    except FileNotFoundError:
        raise HTTPException(404, "File not found in repository.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/handoff")
def synthlm_handoff(project_id: str, payload: HandoffRequest | None = None) -> dict[str, Any]:
    root = _root(project_id)
    payload = payload or HandoffRequest()
    return service.handoff_pack(project_id, root, payload.question, payload.answer,
                                payload.citations, payload.stats)


@router.get("/llm/models")
def synthlm_llm_models(project_id: str) -> dict[str, Any]:
    _root(project_id)
    cfg = service.current_llm(project_id)
    base = cfg.get("base_url") or "http://127.0.0.1:11434"
    return {"configured": service.llm_public(cfg),
            "ollama_models": service.ollama_tags(base)}


@router.post("/llm/config")
def synthlm_llm_config(project_id: str, payload: LlmConfigRequest) -> dict[str, Any]:
    _root(project_id)
    try:
        return service.set_llm_config(payload.kind, payload.base_url, payload.model,
                                      payload.api_key, project_id=project_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@router.post("/llm/discover")
def synthlm_llm_discover(project_id: str, payload: DiscoverRequest) -> dict[str, Any]:
    _root(project_id)
    import httpx

    kind = payload.kind if payload.kind in ("ollama", "openai", "anthropic") else "openai"
    base = (payload.base_url or "").strip().rstrip("/") or (
        "http://127.0.0.1:11434" if kind == "ollama" else "https://api.openai.com/v1")
    try:
        base = service.validate_llm_url(base, kind)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    try:
        if kind == "ollama":
            tags = service.ollama_tags(base)
            return {"ok": bool(tags), "models": [t["name"] for t in tags],
                    "detail": f"{len(tags)} Ollama model(s) at {base}" if tags
                    else f"nothing reachable at {base}"}
        if kind == "anthropic":
            headers = {"x-api-key": payload.api_key.strip(), "anthropic-version": "2023-06-01"}
            trimmed = base[:-3] if base.endswith("/v1") else base
            r = httpx.get(f"{trimmed}/v1/models", headers=headers, timeout=15)
            ids = [m.get("id", "") for m in r.json().get("data", [])] if r.status_code == 200 else []
            return {"ok": r.status_code == 200, "models": [i for i in ids if i],
                    "detail": f"Anthropic /v1/models -> HTTP {r.status_code}"}
        headers = {"Authorization": f"Bearer {payload.api_key.strip()}"} if payload.api_key.strip() else {}
        r = httpx.get(f"{base}/models", headers=headers, timeout=15)
        ids = [m.get("id", "") for m in r.json().get("data", [])] if r.status_code == 200 else []
        return {"ok": r.status_code == 200, "models": [i for i in ids if i],
                "detail": f"{base}/models -> HTTP {r.status_code}"}
    except Exception as exc:
        return {"ok": False, "models": [], "detail": f"cannot reach {base}: {exc}"}


@router.post("/llm/disconnect")
def synthlm_llm_disconnect(project_id: str) -> dict[str, Any]:
    _root(project_id)
    service.disconnect_llm(project_id)
    return {"ok": True}


@router.post("/drive")
def synthlm_drive(project_id: str, payload: ChatRequest) -> StreamingResponse:
    root = _root(project_id)
    return _stream(service.drive(project_id, root, payload.question, payload.budget))


@router.post("/check")
def synthlm_check(project_id: str, payload: CheckRequest) -> dict[str, Any]:
    root = _root(project_id)
    return service.check_citations(project_id, root, payload.answer)


@router.get("/tree")
def synthlm_tree(project_id: str) -> dict[str, Any]:
    root = _root(project_id)
    return service.tree(project_id, root)


@router.post("/tree/annotate")
def synthlm_tree_annotate(project_id: str) -> dict[str, Any]:
    root = _root(project_id)
    return service.annotate_tree(project_id, root)


@router.get("/last")
def synthlm_last(project_id: str) -> dict[str, Any]:
    root = _root(project_id)
    return service.last_answer(project_id, root)


@router.post("/selftest")
def synthlm_selftest(project_id: str) -> dict[str, Any]:
    root = _root(project_id)
    return service.run_selftest(project_id, root)


@router.get("/report")
def synthlm_report(project_id: str) -> dict[str, Any]:
    _root(project_id)
    return service.report()
