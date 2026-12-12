import asyncio
import secrets
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal

from fastapi import FastAPI, File, HTTPException, Query, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from app.config import API_TOKEN, CORS_ORIGINS, MAX_UPLOAD_SIZE_BYTES, REPOS_DIR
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
    }


@app.get("/api/projects", response_model=List[ProjectResponse])
def get_all_projects() -> List[Dict[str, Any]]:
    return list_projects()


@app.get("/api/projects/{project_id}", response_model=ProjectResponse)
def get_single_project(project_id: str) -> Dict[str, Any]:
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
    project_id = f"demo-{uuid.uuid4().hex}"
    project_name = "FinPulse Payment & Ledger (Presentation)"
    root_path = REPOS_DIR / project_id
    now = _now_iso()

    upsert_project(
        {
            "id": project_id,
            "name": project_name,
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
        update_project_status(project_id, "failed", _now_iso(), "Could not acquire demo workspace.")
        raise HTTPException(500, "Could not acquire demo workspace.")
    await _run_analysis_pipeline(project_id, project_name, root_path, is_demo=True)
    proj = get_project(project_id)
    assert proj is not None
    return proj


@app.post("/api/projects/upload", response_model=ProjectResponse)
async def upload_zip_project(file: UploadFile = File(...)) -> Dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a valid .zip repository archive.")

    raw_bytes = await file.read(MAX_UPLOAD_SIZE_BYTES + 1)
    if len(raw_bytes) > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="ZIP exceeds upload limit.")
    project_id = f"zip-{uuid.uuid4().hex}"
    project_name = Path(file.filename).stem or "uploaded-repository"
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
def get_project_file_content(project_id: str, path: str = Query(..., min_length=1)) -> FileContentResponse:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    blob = _require_analysis(project_id)

    try:
        root = approved_workspace(project_id, Path(proj["root_path"]))
        content, lang = read_project_file(root, path, blob["graph"]["nodes"],
                                          unified=blob["summary"].get("engine") == "unified-i1")
    except OSError:
        raise HTTPException(404, "File unavailable in the approved workspace.")
    except ValueError:
        raise HTTPException(409, "File no longer matches the analysis.")

    norm_path = path.replace("\\", "/")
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
