"""Vercel Python entrypoint: exposes the FastAPI app as one Fluid function.

Local development does not use this file (run backend/ via uvicorn).
On Vercel the filesystem is read-only except /tmp, so mutable state starts
under /tmp via CODERED_DATA_DIR. When a private Blob store is connected, the
middleware below mirrors the SQLite snapshot and repo archives there so a
project survives instance rotation; see docs/VERCEL_DEPLOY_PLAN.md.

`app` is always defined at module level: if the real application fails to
import, a tiny ASGI app takes its place and explains why on every route.
A bare ImportError here otherwise surfaces only as the platform's opaque
"FUNCTION_INVOCATION_FAILED".
"""
import asyncio
import io
import json
import os
import re
import shutil
import sqlite3
import sys
import time
import traceback
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote

# Serverless default: writable state under /tmp. Overridable in the
# Vercel dashboard if a persistent store is attached later.
os.environ.setdefault("CODERED_DATA_DIR", "/tmp/codered-data")

_BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(_BACKEND))

_DATA_DIR = Path(os.environ.get("CODERED_DATA_DIR", "/tmp/codered-data"))
_DB_PATH = _DATA_DIR / "codebase_intel.db"
_REPOS_DIR = _DATA_DIR / "repos"
_DB_BLOB_PATH = "state/codebase_intel.db"
_PROJECT_PATH_RE = re.compile(r"^/api/projects/([^/]+)(?:/(.*))?$")
_CREATE_PROJECT_PATHS = {
    "/api/projects/demo",
    "/api/projects/upload",
    "/api/projects/upload/complete",
    "/api/projects/github",
}

_blob_module = None
_blob_import_checked = False
_blob_checked_at = 0.0
_db_etag: str | None = None
_repo_etags: dict[str, str] = {}
_blob_lock = asyncio.Lock()


def _log_blob_issue(action: str, exc: BaseException) -> None:
    # flush=True: the function runtime freezes instances between requests and
    # block-buffered stderr would otherwise swallow the message entirely.
    print(
        f"Blob state {action} failed: {type(exc).__name__}: {exc}",
        file=sys.stderr,
        flush=True,
    )


def _blob():
    global _blob_module, _blob_import_checked
    if _blob_module is not None or _blob_import_checked:
        return _blob_module
    _blob_import_checked = True
    try:
        from vercel import blob

        _blob_module = blob
    except Exception as exc:
        _log_blob_issue("SDK import", exc)
    return _blob_module


def _blob_configured() -> bool:
    return bool(
        os.environ.get("BLOB_STORE_ID")
        or os.environ.get("BLOB_READ_WRITE_TOKEN")
        or os.environ.get("VERCEL_BLOB_READ_WRITE_TOKEN")
    )


def _is_blob_not_found(exc: BaseException) -> bool:
    return isinstance(exc, FileNotFoundError) or type(exc).__name__ == "BlobNotFoundError"


async def _head_blob(pathname: str):
    blob = _blob()
    if blob is None:
        return None
    try:
        return await blob.head_blob(pathname)
    except Exception as exc:
        if not _is_blob_not_found(exc):
            _log_blob_issue(f"head {pathname}", exc)
        return None


async def _get_blob_fresh(pathname: str, metadata=None):
    """Download a blob bypassing the CDN copy, verified by ETag.

    Plain pathname reads can serve the previous version for up to the blob's
    cache lifetime (60 s here) right after an overwrite — long enough for a
    just-created project to look missing. Try the head result's download URL
    and ETag-busted delivery URLs, and only accept a body whose ETag matches
    the head result.
    """
    blob = _blob()
    expected = getattr(metadata, "etag", None) if metadata is not None else None
    candidates: list[str] = []
    if metadata is not None:
        download_url = getattr(metadata, "download_url", None)
        if download_url:
            candidates.append(download_url)
        url = getattr(metadata, "url", None)
        if url and expected:
            clean = quote(str(expected).strip(chr(34)), safe="")
            candidates.append(f"{url}?v={clean}")
            candidates.append(f"{url}?v={clean}-{time.time_ns()}")
    candidates.append(pathname)
    last = None
    for source in dict.fromkeys(candidates):
        result = await blob.get_blob(source, access="private")
        last = result
        body_etag = getattr(getattr(result, "metadata", None), "etag", None)
        if not expected or body_etag == expected:
            return result
    return last


def _db_snapshot_bytes() -> bytes | None:
    if not _DB_PATH.exists():
        return None
    _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    snapshot = _DATA_DIR / ".state-sync.db"
    snapshot.unlink(missing_ok=True)
    source = sqlite3.connect(str(_DB_PATH))
    target = sqlite3.connect(str(snapshot))
    try:
        source.backup(target)
        target.commit()
    finally:
        target.close()
        source.close()
    try:
        return snapshot.read_bytes()
    finally:
        snapshot.unlink(missing_ok=True)


def _ensure_db_schema() -> None:
    from app.database import init_db

    init_db()


def _merge_db_bytes(remote_bytes: bytes, local_bytes: bytes, project_id: str, *, delete: bool) -> bytes:
    """Copy one project's rows from a stale local snapshot into the newest DB.

    Whole-file uploads are last-writer-wins: without this merge, two instances
    creating projects concurrently overwrite each other. The remote DB stays
    authoritative; only the affected project's rows are layered on top.
    """
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    stamp = f"{time.time_ns()}"
    remote_path = _DATA_DIR / f".merge-remote-{stamp}.db"
    local_path = _DATA_DIR / f".merge-local-{stamp}.db"
    remote_path.write_bytes(remote_bytes)
    local_path.write_bytes(local_bytes)
    conn = sqlite3.connect(str(remote_path))
    try:
        conn.execute("PRAGMA foreign_keys=OFF")
        if delete:
            conn.execute("DELETE FROM analyses WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM source_artifacts WHERE project_id = ?", (project_id,))
            conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        else:
            conn.execute("ATTACH DATABASE ? AS src", (str(local_path),))
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO projects SELECT * FROM src.projects WHERE id = ?",
                    (project_id,),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO analyses SELECT * FROM src.analyses WHERE project_id = ?",
                    (project_id,),
                )
                conn.execute(
                    "INSERT OR REPLACE INTO source_artifacts "
                    "SELECT * FROM src.source_artifacts WHERE project_id = ?",
                    (project_id,),
                )
            finally:
                conn.execute("DETACH DATABASE src")
        conn.commit()
    finally:
        conn.close()
    try:
        return remote_path.read_bytes()
    finally:
        remote_path.unlink(missing_ok=True)
        local_path.unlink(missing_ok=True)


async def _restore_db() -> None:
    global _blob_checked_at, _db_etag
    blob = _blob()
    if blob is None:
        return
    # Always re-check the ETag: a 5-second cache can hand a just-created
    # project a stale DB and a spurious 404 on the very next request.
    metadata = await _head_blob(_DB_BLOB_PATH)
    _blob_checked_at = time.monotonic()
    if metadata is None:
        return
    etag = getattr(metadata, "etag", None)
    if etag and etag == _db_etag and _DB_PATH.exists():
        return
    try:
        result = await _get_blob_fresh(_DB_BLOB_PATH, metadata)
        body = result.body
        if not body:
            return
        _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary = _DB_PATH.with_suffix(".restore.tmp")
        temporary.write_bytes(body)
        temporary.replace(_DB_PATH)
        await asyncio.to_thread(_ensure_db_schema)
        # Cache only the ETag of the body actually downloaded. Recording the
        # head ETag after a stale-body download would pin this instance to
        # the old snapshot until the next unrelated upload.
        _db_etag = getattr(getattr(result, "metadata", None), "etag", None) or _db_etag
    except Exception as exc:
        if not _is_blob_not_found(exc):
            _log_blob_issue("database restore", exc)


async def _sync_db(
    *,
    project_id: str | None = None,
    delete: bool = False,
    base_etag: str | None = None,
) -> None:
    global _blob_checked_at, _db_etag
    blob = _blob()
    if blob is None:
        return
    data = await asyncio.to_thread(_db_snapshot_bytes)
    if data is None:
        return
    if project_id:
        # If another instance committed while this request was running, layer
        # this project's rows onto that newer DB instead of overwriting it.
        metadata = await _head_blob(_DB_BLOB_PATH)
        remote_etag = getattr(metadata, "etag", None) if metadata is not None else None
        if metadata is not None and remote_etag != base_etag:
            try:
                remote = await _get_blob_fresh(_DB_BLOB_PATH, metadata)
                data = await asyncio.to_thread(
                    _merge_db_bytes, remote.body, data, project_id, delete=delete
                )
            except Exception as exc:
                if not _is_blob_not_found(exc):
                    _log_blob_issue("database merge", exc)
    result = await blob.put_blob(
        _DB_BLOB_PATH,
        data,
        access="private",
        allow_overwrite=True,
        cache_control_max_age=60,
        content_type="application/x-sqlite3",
    )
    _db_etag = result.etag
    _blob_checked_at = time.monotonic()


def _repo_zip_bytes(project_id: str) -> bytes | None:
    root = _REPOS_DIR / project_id
    if not root.is_dir():
        return None
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file() and not path.is_symlink():
                archive.write(path, path.relative_to(root).as_posix())
    return buffer.getvalue()


def _extract_repo_zip(project_id: str, data: bytes) -> None:
    root = _REPOS_DIR / project_id
    staging = _REPOS_DIR / f".restore-{project_id}.tmp"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)
    staging_root = staging.resolve()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for info in archive.infolist():
            pure = PurePosixPath(info.filename)
            if not info.filename or info.is_dir() or pure.is_absolute() or ".." in pure.parts:
                continue
            target = (staging / Path(*pure.parts)).resolve()
            if target != staging_root and staging_root not in target.parents:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("wb") as destination:
                shutil.copyfileobj(source, destination)
    if root.exists():
        shutil.rmtree(root)
    staging.replace(root)


def _repo_blob_path(project_id: str) -> str:
    return f"repos/{project_id}.zip"


async def _restore_repo(project_id: str) -> None:
    blob = _blob()
    if blob is None or not project_id:
        return
    pathname = _repo_blob_path(project_id)
    metadata = await _head_blob(pathname)
    etag = getattr(metadata, "etag", None) if metadata is not None else None
    root = _REPOS_DIR / project_id
    if etag and _repo_etags.get(project_id) == etag and root.is_dir() and any(root.iterdir()):
        return
    # A failed head must not skip the download: when the local tree is missing
    # the archive GET is the authoritative check.
    if metadata is None and root.is_dir() and any(root.iterdir()):
        return
    try:
        result = await _get_blob_fresh(pathname, metadata)
        await asyncio.to_thread(_extract_repo_zip, project_id, result.body)
        body_etag = getattr(getattr(result, "metadata", None), "etag", None)
        if body_etag:
            _repo_etags[project_id] = body_etag
        print(
            f"Blob repo restored {project_id}: {len(result.body)} zip bytes",
            file=sys.stderr,
            flush=True,
        )
    except Exception as exc:
        if not _is_blob_not_found(exc):
            _log_blob_issue(f"repository restore {project_id}", exc)


async def _sync_project_blob(project_id: str) -> None:
    blob = _blob()
    if blob is None or not project_id:
        return
    data = await asyncio.to_thread(_repo_zip_bytes, project_id)
    if data is None:
        return
    result = await blob.put_blob(
        _repo_blob_path(project_id),
        data,
        access="private",
        allow_overwrite=True,
        cache_control_max_age=60,
        content_type="application/zip",
    )
    _repo_etags[project_id] = result.etag


async def _delete_project_blob(project_id: str) -> None:
    blob = _blob()
    if blob is None or not project_id:
        return
    try:
        await blob.delete_blob(_repo_blob_path(project_id))
    except Exception as exc:
        if not _is_blob_not_found(exc):
            _log_blob_issue(f"repository delete {project_id}", exc)
    _repo_etags.pop(project_id, None)


def _match_project_path(path: str) -> re.Match[str] | None:
    return _PROJECT_PATH_RE.match(path)


def _needs_repository(path: str) -> tuple[str | None, bool]:
    match = _match_project_path(path)
    if not match:
        return None, False
    project_id, rest = match.group(1), match.group(2) or ""
    return project_id, rest.startswith("files") or rest.startswith("synthlm")


async def _sync_after_mutation(
    path: str,
    method: str,
    status: int,
    body: bytes,
    *,
    base_etag: str | None = None,
) -> None:
    if not (200 <= status < 300):
        return
    if method == "DELETE":
        match = _match_project_path(path)
        project_id = match.group(1) if match else None
        if project_id:
            await _delete_project_blob(project_id)
        await _sync_db(project_id=project_id, delete=True, base_etag=base_etag)
        return
    try:
        payload = json.loads(body.decode("utf-8"))
    except Exception:
        return
    project_id = payload.get("id") if isinstance(payload, dict) else None
    if isinstance(project_id, str) and project_id:
        await _sync_project_blob(project_id)
        await _sync_db(project_id=project_id, base_etag=base_etag)
    else:
        await _sync_db(base_etag=base_etag)


class _BlobStateMiddleware:
    """Best-effort durable state bridge for Vercel's ephemeral instances.

    Reads restore the SQLite snapshot (and, for file/SynthLM routes, the repo
    archive). Project creation/deletion writes the archive first, then the DB
    snapshot acts as the commit marker. Failures are logged and never replace
    an otherwise successful API response.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or not _blob_configured() or _blob() is None:
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        method = scope.get("method", "GET")
        db_etag_before = _db_etag
        if path.startswith("/api/projects"):
            async with _blob_lock:
                await _restore_db()
                db_etag_before = _db_etag
                project_id, needs_repo = _needs_repository(path)
                if needs_repo and project_id:
                    await _restore_repo(project_id)

        sync_needed = (method == "POST" and path in _CREATE_PROJECT_PATHS) or (
            method == "DELETE" and _match_project_path(path) is not None
        )
        if not sync_needed:
            await self.app(scope, receive, send)
            return

        start_message = None
        chunks: list[bytes] = []

        async def capture_send(message):
            nonlocal start_message
            if message["type"] == "http.response.start":
                start_message = message
            elif message["type"] == "http.response.body":
                chunks.append(message.get("body", b"") or b"")

        await self.app(scope, receive, capture_send)
        if start_message is None:
            return
        body = b"".join(chunks)
        status = int(start_message.get("status", 500))
        if 200 <= status < 300:
            try:
                async with _blob_lock:
                    await _sync_after_mutation(path, method, status, body, base_etag=db_etag_before)
            except Exception as exc:
                _log_blob_issue("post-response sync", exc)
        await send(start_message)
        await send({"type": "http.response.body", "body": body})


def _bundle_report() -> dict:
    """What the deployed function actually contains. Diagnostic only."""
    from importlib import metadata

    def tree(root: Path, depth: int = 2, limit: int = 80) -> list[str]:
        out: list[str] = []
        base = len(root.parts)
        try:
            for path in sorted(root.rglob("*")):
                if len(path.parts) - base > depth:
                    continue
                if path.is_dir():
                    out.append(str(path.relative_to(root)) + "/")
                if len(out) >= limit:
                    break
        except Exception as exc:  # pragma: no cover
            out.append(f"<tree failed: {exc}>")
        return out

    task = _BACKEND.parent
    return {
        "python": sys.version,
        "backend_exists": _BACKEND.exists(),
        "task_root": sorted(p.name for p in task.iterdir())[:40] if task.exists() else [],
        "tree": tree(task),
        "packages": sorted(
            f"{d.metadata['Name']}=={d.version}"
            for d in metadata.distributions()
            if d.metadata["Name"]
        )[:80],
    }


def _failure_app(exc: BaseException):
    """ASGI app that reports the boot error instead of a blank 500."""
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    sys.stderr.write(detail)

    async def report(request):
        return JSONResponse(
            {"boot": "failed", "error": detail[-4000:], "bundle": _bundle_report()},
            status_code=500,
        )

    return Starlette(routes=[Route("/{path:path}", report)])


def _load():
    try:
        from app.main import app as application
        return _BlobStateMiddleware(application)
    except BaseException as exc:
        return _failure_app(exc)


# Top-level name, always bound: the platform's entrypoint detector needs it.
app = _load()
