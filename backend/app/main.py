import asyncio
import os
import re
import secrets
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from app.config import API_TOKEN, CORS_ORIGINS, DATA_DIR, MAX_UPLOAD_SIZE_BYTES, REPOS_DIR
from app.graph_engine import GraphIndex, GraphTraversalEngine, SymbolSearchEngine, WorkflowAnalyzer
from app.database import (
    delete_project,
    get_analysis_blob,
    get_artifact,
    get_project,
    init_db,
    list_projects,
    save_analysis,
    update_project_status,
    upsert_project,
)
from app.models.schemas import (
    FileContentResponse,
    GitHubImportRequest,
    GraphNode,
    GraphData,
    ImpactReport,
    ProjectResponse,
    ZipUploadCompleteRequest,
)
from app.services.analyzer import compute_impact_analysis
from app.services.unified import analyze_workspace
from app.services.workspace import approved_workspace, read_project_file
from app.services.demo_repo import materialize_demo_repo
from app.services.extractor import ExtractionError, download_github_repo, safe_extract_zip_bytes
from app.ws import ws_manager

# SynthLM is optional at startup: a missing retrieval dependency must not take
# down the unrelated graph/project routes. Its routes simply stay unmounted.
SYNTHLM_AVAILABLE = True
SYNTHLM_IMPORT_ERROR: str | None = None
try:
    from app.synthlm.router import router as synthlm_router
except Exception as exc:  # pragma: no cover - exercised only on broken envs
    SYNTHLM_AVAILABLE = False
    SYNTHLM_IMPORT_ERROR = f"{type(exc).__name__}: {exc}"

app = FastAPI(
    title="Codebase Intelligence & Visualisation Platform API",
    version="1.0.0",
    description="Team Eternals — Static AST, Dependency, Call Graph, Impact & SynthLM Engine",
)

_wildcard_cors = "*" in CORS_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=not _wildcard_cors,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key"],
)

if SYNTHLM_AVAILABLE:
    app.include_router(synthlm_router)


@app.middleware("http")
async def require_api_token(request: Request, call_next):
    """Shared-secret gate for /api when CODERED_API_TOKEN is set (health exempt)."""
    if not API_TOKEN:
        return await call_next(request)
    path = request.url.path
    if path == "/api/health" or not path.startswith("/api"):
        return await call_next(request)
    supplied = request.headers.get("authorization", "")
    token = supplied[7:].strip() if supplied.lower().startswith("bearer ") else ""
    token = token or request.headers.get("x-api-key", "")
    if not secrets.compare_digest(token, API_TOKEN):
        return JSONResponse({"detail": "Unauthorized."}, status_code=401)
    return await call_next(request)


@app.on_event("startup")
def on_startup() -> None:
    init_db()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


DEMO_PROJECT_ID = "demo-presentation"
DEMO_PROJECT_NAME = "FinPulse Payment & Ledger (Presentation)"
_DEMO_SEED_LOCK = threading.Lock()


def _ready_demo() -> Dict[str, Any] | None:
    proj = get_project(DEMO_PROJECT_ID)
    if proj and proj["status"] == "completed" and get_analysis_blob(DEMO_PROJECT_ID):
        return proj
    return None


def _seed_presentation_demo_sync() -> Dict[str, Any]:
    """Guarantee the presentation demo exists on this instance.

    Hosted instances are ephemeral, so the demo uses a fixed id and is
    (re)created idempotently whenever a route needs it and it is missing.
    """
    with _DEMO_SEED_LOCK:
        ready = _ready_demo()
        if ready is not None:
            return ready
        root_path = REPOS_DIR / DEMO_PROJECT_ID
        if root_path.exists():
            shutil.rmtree(root_path)
        now = _now_iso()
        upsert_project(
            {
                "id": DEMO_PROJECT_ID,
                "name": DEMO_PROJECT_NAME,
                "source_type": "demo",
                "source_url": None,
                "status": "processing",
                "created_at": now,
                "updated_at": now,
                "root_path": str(root_path),
                "error_message": None,
                "is_demo": True,
            }
        )
        try:
            materialize_demo_repo(root_path)
        except OSError:
            update_project_status(DEMO_PROJECT_ID, "failed", _now_iso(), "Could not acquire demo workspace.")
            raise HTTPException(500, "Could not acquire demo workspace.")
        asyncio.run(
            _run_analysis_pipeline(DEMO_PROJECT_ID, DEMO_PROJECT_NAME, root_path, is_demo=True)
        )
        proj = get_project(DEMO_PROJECT_ID)
        if proj is None:  # pragma: no cover - pipeline just saved it
            raise HTTPException(500, "Could not create presentation demo.")
        return proj


async def _run_analysis_pipeline(project_id: str, project_name: str, root_path: Path, is_demo: bool = False) -> None:
    async def progress_cb(stage: str, pct: int, detail: str) -> None:
        await ws_manager.broadcast(
            project_id,
            {"project_id": project_id, "stage": stage, "progress": pct, "detail": detail},
        )

    try:
        update_project_status(project_id, "processing", _now_iso())
        await progress_cb("analyzing", 15, "Analyzing approved workspace")
        result = await asyncio.to_thread(analyze_workspace, project_id, project_name, root_path, is_demo)
        await progress_cb("persisting", 90, "Saving validated source and graph views")
        await asyncio.to_thread(save_analysis, project_id=project_id, created_at=_now_iso(), **result)
        await ws_manager.broadcast(
            project_id,
            {"project_id": project_id, "stage": "completed", "progress": 100, "detail": "Analysis ready."},
        )
    except Exception as exc:
        message = f"Unified analysis failed ({type(exc).__name__})."
        update_project_status(project_id, "failed", _now_iso(), message)
        await ws_manager.broadcast(
            project_id,
            {"project_id": project_id, "stage": "failed", "progress": 0, "detail": message},
        )
        raise


@app.get("/api/health")
def health_check() -> Dict[str, Any]:
    return {
        "status": "ok",
        "service": "codebase-intelligence-api",
        "timestamp": _now_iso(),
        "synthlm_available": SYNTHLM_AVAILABLE,
        "synthlm_error": SYNTHLM_IMPORT_ERROR,
        "auth_required": bool(API_TOKEN),
        "data_dir": str(DATA_DIR),
        "repos_dir": str(REPOS_DIR),
    }


@app.get("/api/projects", response_model=List[ProjectResponse])
def get_all_projects() -> List[Dict[str, Any]]:
    _seed_presentation_demo_sync()
    return list_projects()


@app.get("/api/projects/{project_id}", response_model=ProjectResponse)
def get_single_project(project_id: str) -> Dict[str, Any]:
    if project_id == DEMO_PROJECT_ID:
        return _seed_presentation_demo_sync()
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return proj


@app.delete("/api/projects/{project_id}")
async def delete_project_endpoint(project_id: str) -> Dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    root = Path(proj.get("root_path") or "")
    # Only ever remove a workspace that lives directly under REPOS_DIR.
    repos_root = REPOS_DIR.resolve()
    target = root.resolve() if str(root) else repos_root
    await asyncio.to_thread(delete_project, project_id)
    if target.parent == repos_root and target != repos_root:
        await asyncio.to_thread(shutil.rmtree, target, ignore_errors=True)
    return {"deleted": project_id}


@app.post("/api/projects/demo", response_model=ProjectResponse)
async def create_and_analyze_demo() -> Dict[str, Any]:
    return await asyncio.to_thread(_seed_presentation_demo_sync)


async def _create_project_from_zip_bytes(raw_bytes: bytes, filename: str) -> Dict[str, Any]:
    if not filename or not filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a valid .zip repository archive.")
    if len(raw_bytes) > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="ZIP exceeds upload limit.")

    project_id = f"zip-{uuid.uuid4().hex}"
    project_name = Path(filename).stem or "uploaded-repository"
    root_path = REPOS_DIR / project_id
    now = _now_iso()
    upsert_project(
        {
            "id": project_id,
            "name": project_name,
            "source_type": "zip",
            "source_url": None,
            "status": "processing",
            "created_at": now,
            "updated_at": now,
            "root_path": str(root_path),
            "error_message": None,
            "is_demo": False,
        }
    )
    try:
        safe_extract_zip_bytes(raw_bytes, root_path)
    except ExtractionError as exc:
        update_project_status(project_id, "failed", _now_iso(), str(exc))
        raise HTTPException(status_code=400, detail=str(exc))

    await _run_analysis_pipeline(project_id, project_name, root_path, is_demo=False)
    proj = get_project(project_id)
    assert proj is not None
    return proj


@app.post("/api/projects/upload", response_model=ProjectResponse)
async def upload_zip_project(file: UploadFile = File(...)) -> Dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a valid .zip repository archive.")
    raw_bytes = await file.read(MAX_UPLOAD_SIZE_BYTES + 1)
    return await _create_project_from_zip_bytes(raw_bytes, file.filename)


# --- Chunked ZIP upload -----------------------------------------------------
# Hosted functions accept only ~4.5 MB request bodies, so the browser sends a
# large ZIP as small parts. Parts live in Blob when configured (survives
# instance rotation) or on local disk for the desktop app.
_UPLOAD_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,80}$")
_MAX_UPLOAD_CHUNK_BYTES = 4 * 1024 * 1024
_MAX_UPLOAD_CHUNKS = 64


def _valid_upload_id(upload_id: str) -> bool:
    return bool(_UPLOAD_ID_RE.fullmatch(upload_id))


def _blob_sync_module():
    if not (
        os.environ.get("BLOB_STORE_ID")
        or os.environ.get("BLOB_READ_WRITE_TOKEN")
        or os.environ.get("VERCEL_BLOB_READ_WRITE_TOKEN")
    ):
        return None
    try:
        from vercel.blob import sync as blob

        return blob
    except Exception:
        return None


def _upload_chunk_path(upload_id: str, index: int) -> str:
    return f"uploads/{upload_id}/part-{index:06d}"


def _store_upload_chunk(upload_id: str, index: int, data: bytes) -> None:
    blob = _blob_sync_module()
    if blob is not None:
        blob.put_blob(
            _upload_chunk_path(upload_id, index),
            data,
            access="private",
            allow_overwrite=True,
            cache_control_max_age=60,
            content_type="application/octet-stream",
        )
        return
    directory = DATA_DIR / "upload-chunks" / upload_id
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"part-{index:06d}").write_bytes(data)


def _load_upload_bytes(upload_id: str, total: int) -> bytes:
    blob = _blob_sync_module()
    parts: List[bytes] = []
    size = 0
    if blob is not None:
        for index in range(total):
            pathname = _upload_chunk_path(upload_id, index)
            size += blob.head_blob(pathname).size
            if size > MAX_UPLOAD_SIZE_BYTES:
                raise ValueError("ZIP exceeds upload limit.")
            parts.append(blob.get_blob(pathname, access="private").body)
        return b"".join(parts)
    directory = DATA_DIR / "upload-chunks" / upload_id
    for index in range(total):
        chunk = directory / f"part-{index:06d}"
        size += chunk.stat().st_size
        if size > MAX_UPLOAD_SIZE_BYTES:
            raise ValueError("ZIP exceeds upload limit.")
        parts.append(chunk.read_bytes())
    return b"".join(parts)


def _delete_upload_parts(upload_id: str, total: int) -> None:
    blob = _blob_sync_module()
    if blob is not None:
        try:
            blob.delete_blob([_upload_chunk_path(upload_id, index) for index in range(total)])
        except Exception:
            pass
        return
    shutil.rmtree(DATA_DIR / "upload-chunks" / upload_id, ignore_errors=True)


@app.post("/api/projects/upload/chunk")
async def upload_zip_chunk(
    upload_id: str = Form(...),
    index: int = Form(...),
    total: int = Form(...),
    chunk: UploadFile = File(...),
) -> Dict[str, Any]:
    if not _valid_upload_id(upload_id):
        raise HTTPException(status_code=400, detail="Invalid upload id.")
    if not (1 <= total <= _MAX_UPLOAD_CHUNKS and 0 <= index < total):
        raise HTTPException(status_code=400, detail="Invalid chunk position.")
    data = await chunk.read(_MAX_UPLOAD_CHUNK_BYTES + 1)
    if len(data) > _MAX_UPLOAD_CHUNK_BYTES:
        raise HTTPException(status_code=413, detail="Upload chunk is too large.")
    await asyncio.to_thread(_store_upload_chunk, upload_id, index, data)
    return {"received": index + 1, "total": total}


@app.post("/api/projects/upload/complete", response_model=ProjectResponse)
async def complete_zip_chunk_upload(payload: ZipUploadCompleteRequest) -> Dict[str, Any]:
    if not _valid_upload_id(payload.upload_id):
        raise HTTPException(status_code=400, detail="Invalid upload id.")
    try:
        raw_bytes = await asyncio.to_thread(_load_upload_bytes, payload.upload_id, payload.total)
    except FileNotFoundError:
        raise HTTPException(status_code=400, detail="Upload is incomplete; a chunk is missing.")
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc))
    try:
        return await _create_project_from_zip_bytes(raw_bytes, payload.filename)
    finally:
        await asyncio.to_thread(_delete_upload_parts, payload.upload_id, payload.total)


@app.post("/api/projects/github", response_model=ProjectResponse)
async def import_github_project(payload: GitHubImportRequest) -> Dict[str, Any]:
    project_id = f"gh-{uuid.uuid4().hex}"
    root_path = REPOS_DIR / project_id
    now = _now_iso()

    upsert_project(
        {
            "id": project_id,
            "name": payload.url,
            "source_type": "github",
            "source_url": payload.url,
            "status": "processing",
            "created_at": now,
            "updated_at": now,
            "root_path": str(root_path),
            "error_message": None,
            "is_demo": False,
        }
    )

    try:
        repo_name = await download_github_repo(payload.url, root_path, branch=payload.branch)
    except ExtractionError as exc:
        update_project_status(project_id, "failed", _now_iso(), str(exc))
        raise HTTPException(status_code=400, detail=str(exc))

    upsert_project(
        {
            "id": project_id,
            "name": repo_name,
            "source_type": "github",
            "source_url": payload.url,
            "status": "processing",
            "created_at": now,
            "updated_at": _now_iso(),
            "root_path": str(root_path),
            "error_message": None,
            "is_demo": False,
        }
    )

    await _run_analysis_pipeline(project_id, repo_name, root_path, is_demo=False)
    proj = get_project(project_id)
    assert proj is not None
    return proj


def _require_analysis(project_id: str) -> Dict[str, Any]:
    if project_id == DEMO_PROJECT_ID:
        _seed_presentation_demo_sync()
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    blob = get_analysis_blob(project_id)
    if not blob or proj["status"] != "completed":
        raise HTTPException(status_code=409, detail=f"Analysis not ready (status: {proj['status']}).")
    return blob


@app.get("/api/projects/{project_id}/analysis")
def get_project_analysis(project_id: str) -> Dict[str, Any]:
    summary = _require_analysis(project_id)["summary"]
    return {"engine": "legacy", **summary}


def _artifact(project_id: str, *, intelligence=False):
    if project_id == DEMO_PROJECT_ID:
        _seed_presentation_demo_sync()
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found.")
    if project["status"] != "completed":
        raise HTTPException(409, "Analysis not ready.")
    try:
        value = get_artifact(project_id, intelligence=intelligence)
    except ValueError:
        raise HTTPException(500, "Stored analysis artifact failed integrity validation.")
    if value is None:
        raise HTTPException(404, "Legacy project has no unified artifact.")
    return value


@app.get("/api/projects/{project_id}/analysis-bundle")
def get_source_bundle(project_id: str):
    return Response(_artifact(project_id), media_type="application/json")


@app.get("/api/projects/{project_id}/intelligence")
def get_intelligence(project_id: str):
    return _artifact(project_id, intelligence=True)


def _confirmed_index(project_id: str):
    graph = GraphData.model_validate(_require_analysis(project_id)["graph"])
    return GraphIndex(GraphData(nodes=graph.nodes, edges=[e for e in graph.edges if not e.inferred]))


@app.get("/api/projects/{project_id}/traversal")
def traverse(project_id: str, node_id: str, direction: Literal["upstream", "downstream"] = "downstream",
             relationship: Literal["CALLS", "IMPORTS", "DEPENDS_ON", "INHERITS", "CONTAINS"] = "CALLS",
             depth: int = Query(default=5, ge=0, le=16)):
    index = _confirmed_index(project_id)
    if not index.get_node(node_id):
        raise HTTPException(404, "Unknown projected node")
    engine = GraphTraversalEngine(index)
    walk = engine.upstream if direction == "upstream" else engine.downstream
    return walk(node_id, depth, [relationship])


@app.get("/api/projects/{project_id}/search")
def search_symbols(project_id: str, q: str = Query(min_length=1, max_length=256)):
    return SymbolSearchEngine(_confirmed_index(project_id)).search(q)


@app.get("/api/projects/{project_id}/workflow")
def workflow(project_id: str, node_id: str, depth: int = Query(default=4, ge=0, le=16)):
    index = _confirmed_index(project_id)
    start = index.get_node(node_id)
    if not start or start.type not in {"function", "method"}:
        raise HTTPException(404, "Unknown projected function or method")
    return WorkflowAnalyzer(index).get_workflow_summary(node_id, max_depth=depth)


@app.get("/api/projects/{project_id}/graph")
def get_project_graph(project_id: str) -> Dict[str, Any]:
    return _require_analysis(project_id)["graph"]


@app.get("/api/projects/{project_id}/dependencies")
def get_project_dependencies(project_id: str) -> Dict[str, Any]:
    return _require_analysis(project_id)["dependencies"]


@app.get("/api/projects/{project_id}/call-graph")
def get_project_call_graph(project_id: str) -> Dict[str, Any]:
    return _require_analysis(project_id)["call_graph"]


@app.get("/api/projects/{project_id}/execution-flow")
def get_project_execution_flow(project_id: str) -> Dict[str, Any]:
    return _require_analysis(project_id)["execution_flow"]


@app.get("/api/projects/{project_id}/files")
def get_project_files(project_id: str) -> Dict[str, Any]:
    return _require_analysis(project_id)["files"]


@app.get("/api/projects/{project_id}/files/content", response_model=FileContentResponse)
def get_project_file_content(project_id: str, file_path: str = Query(..., min_length=1)) -> FileContentResponse:
    # NOTE: the parameter must not be named "path": Vercel's /api rewrite
    # injects ?path=<route> into the function URL, and FastAPI would read
    # that injected value instead of the caller's file path.
    if project_id == DEMO_PROJECT_ID:
        _seed_presentation_demo_sync()
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    blob = _require_analysis(project_id)

    try:
        root = approved_workspace(project_id, Path(proj["root_path"]))
        content, lang = read_project_file(root, file_path, blob["graph"]["nodes"],
                                          unified=blob["summary"].get("engine") == "unified-i1")
    except OSError:
        raise HTTPException(404, "File unavailable in the approved workspace.")
    except ValueError:
        raise HTTPException(409, "File no longer matches the analysis.")

    norm_path = file_path.replace("\\", "/")
    symbols = [
        GraphNode(**n)
        for n in blob["graph"]["nodes"]
        if n["file_path"] == norm_path and n["type"] in {"class", "function", "method"}
    ]
    return FileContentResponse(
        path=norm_path,
        language=lang,
        content=content,
        lines=len(content.splitlines()),
        symbols=symbols,
    )


@app.get("/api/projects/{project_id}/impact", response_model=ImpactReport)
def get_project_impact(project_id: str, node_id: str = Query(..., min_length=1)) -> ImpactReport:
    blob = _require_analysis(project_id)
    try:
        return compute_impact_analysis(blob["graph"], node_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.websocket("/ws/projects/{project_id}")
async def project_progress_ws(websocket: WebSocket, project_id: str) -> None:
    await ws_manager.connect(project_id, websocket)
    try:
        while True:
            await asyncio.sleep(15)
            await websocket.send_json({"type": "heartbeat"})
    except WebSocketDisconnect:
        ws_manager.disconnect(project_id, websocket)
    except Exception:
        ws_manager.disconnect(project_id, websocket)
