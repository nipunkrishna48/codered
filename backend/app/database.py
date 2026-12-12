import json
import sqlite3
from hashlib import sha256
from contextlib import contextmanager
from typing import Any, Dict, List, Optional

from app.analysis.contracts import AnalysisBundle
from app.analysis.identity import canonical_json
from app.config import DB_PATH, REPOS_DIR


def _json_text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPOS_DIR.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_url TEXT,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                root_path TEXT NOT NULL,
                error_message TEXT,
                is_demo INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS analyses (
                project_id TEXT PRIMARY KEY,
                summary_json TEXT NOT NULL,
                graph_json TEXT NOT NULL,
                dependencies_json TEXT NOT NULL,
                call_graph_json TEXT NOT NULL,
                execution_flow_json TEXT NOT NULL,
                files_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute("""CREATE TABLE IF NOT EXISTS source_artifacts (
            project_id TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
            bundle TEXT NOT NULL, digest TEXT NOT NULL, intelligence TEXT NOT NULL,
            intelligence_digest TEXT)""")
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(source_artifacts)")}
        if "intelligence_digest" not in columns:
            # Additive migration: legacy rows keep NULL and no fabricated guarantee.
            conn.execute("ALTER TABLE source_artifacts ADD COLUMN intelligence_digest TEXT")
        conn.commit()


@contextmanager
def get_connection():
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
    finally:
        conn.close()


def upsert_project(project: Dict[str, Any]) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO projects (id, name, source_type, source_url, status, created_at, updated_at, root_path, error_message, is_demo)
            VALUES (:id, :name, :source_type, :source_url, :status, :created_at, :updated_at, :root_path, :error_message, :is_demo)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,
                status=excluded.status,
                updated_at=excluded.updated_at,
                root_path=excluded.root_path,
                error_message=excluded.error_message
            """,
            {
                **project,
                "is_demo": 1 if project.get("is_demo") else 0,
            },
        )
        conn.commit()


def update_project_status(project_id: str, status: str, updated_at: str, error_message: Optional[str] = None) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE projects SET status = ?, updated_at = ?, error_message = ? WHERE id = ?",
            (status, updated_at, error_message, project_id),
        )
        conn.commit()


def get_project(project_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["is_demo"] = bool(d["is_demo"])
        return d


def delete_project(project_id: str) -> bool:
    """Delete the project row; analyses/source artifacts cascade via FK."""
    with get_connection() as conn:
        cursor = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()
        return cursor.rowcount > 0


def list_projects() -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["is_demo"] = bool(d["is_demo"])
            result.append(d)
        return result


def save_analysis(
    project_id: str,
    summary: Dict[str, Any],
    graph: Dict[str, Any],
    dependencies: Dict[str, Any],
    call_graph: Dict[str, Any],
    execution_flow: Dict[str, Any],
    files: Dict[str, Any],
    created_at: str,
    bundle: Optional[AnalysisBundle] = None,
    intelligence: Optional[Dict[str, Any]] = None,
) -> None:
    if bundle is not None and (not isinstance(intelligence, dict)
                               or intelligence.get("sourceSnapshotId") != bundle.snapshotId
                               or summary.get("source_snapshot_id") != bundle.snapshotId):
        raise ValueError("Source snapshot and analysis views disagree")
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO analyses (project_id, summary_json, graph_json, dependencies_json, call_graph_json, execution_flow_json, files_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET
                summary_json=excluded.summary_json,
                graph_json=excluded.graph_json,
                dependencies_json=excluded.dependencies_json,
                call_graph_json=excluded.call_graph_json,
                execution_flow_json=excluded.execution_flow_json,
                files_json=excluded.files_json,
                created_at=excluded.created_at
            """,
            (
                project_id,
                json.dumps(summary),
                json.dumps(graph),
                json.dumps(dependencies),
                json.dumps(call_graph),
                json.dumps(execution_flow),
                json.dumps(files),
                created_at,
            ),
        )
        if bundle is not None:
            raw = canonical_json(bundle)
            intelligence_raw = _json_text(intelligence)
            conn.execute(
                """INSERT OR REPLACE INTO source_artifacts
                   (project_id, bundle, digest, intelligence, intelligence_digest)
                   VALUES (?, ?, ?, ?, ?)""",
                (project_id, raw, sha256(raw.encode()).hexdigest(), intelligence_raw,
                 sha256(intelligence_raw.encode()).hexdigest()),
            )
        elif conn.execute("SELECT 1 FROM source_artifacts WHERE project_id=?", (project_id,)).fetchone():
            raise ValueError("Cannot replace unified analysis with legacy views")
        conn.execute("UPDATE projects SET status='completed', updated_at=?, error_message=NULL WHERE id=?",
                     (created_at, project_id))
        conn.commit()


def _load_source_artifacts(conn, project_id: str):
    """Verify stored artifacts and their source-snapshot agreement together."""
    row = conn.execute(
        "SELECT bundle,digest,intelligence,intelligence_digest FROM source_artifacts WHERE project_id=?",
        (project_id,),
    ).fetchone()
    if not row:
        return None
    if sha256(row["bundle"].encode()).hexdigest() != row["digest"]:
        raise ValueError("Persisted bundle checksum mismatch")
    try:
        bundle_data = json.loads(row["bundle"])
    except json.JSONDecodeError as exc:
        raise ValueError("Persisted bundle is not valid JSON") from exc
    if not isinstance(bundle_data, dict):
        raise ValueError("Persisted bundle is not a JSON object")
    bundle_snapshot = bundle_data.get("snapshotId")
    summary_row = conn.execute("SELECT summary_json FROM analyses WHERE project_id=?", (project_id,)).fetchone()
    if summary_row:
        try:
            summary = json.loads(summary_row["summary_json"])
        except json.JSONDecodeError as exc:
            raise ValueError("Persisted summary is not valid JSON") from exc
        if not isinstance(summary, dict):
            raise ValueError("Persisted summary is not a JSON object")
        summary_snapshot = summary.get("source_snapshot_id")
        if summary_snapshot is not None and summary_snapshot != bundle_snapshot:
            raise ValueError("Stored summary source snapshot mismatch")
    if row["intelligence_digest"] is not None:
        if sha256(row["intelligence"].encode()).hexdigest() != row["intelligence_digest"]:
            raise ValueError("Persisted intelligence checksum mismatch")
    try:
        intelligence = json.loads(row["intelligence"])
    except json.JSONDecodeError as exc:
        raise ValueError("Persisted intelligence is not valid JSON") from exc
    if not isinstance(intelligence, dict):
        raise ValueError("Persisted intelligence is not a JSON object")
    # New rows always carry the field; legacy rows without a digest may omit it.
    if intelligence.get("sourceSnapshotId") != bundle_snapshot and (
            intelligence.get("sourceSnapshotId") is not None or row["intelligence_digest"] is not None):
        raise ValueError("Stored intelligence source snapshot mismatch")
    return row["bundle"], intelligence


def get_artifact(project_id: str, *, intelligence: bool = False):
    """Load canonical data only on its dedicated routes, never into chat context."""
    with get_connection() as conn:
        loaded = _load_source_artifacts(conn, project_id)
        if loaded is None:
            return None
        bundle, metadata = loaded
        return metadata if intelligence else bundle


def get_analysis_blob(project_id: str) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM analyses WHERE project_id = ?", (project_id,)).fetchone()
        if not row:
            return None
        return {
            "project_id": row["project_id"],
            "summary": json.loads(row["summary_json"]),
            "graph": json.loads(row["graph_json"]),
            "dependencies": json.loads(row["dependencies_json"]),
            "call_graph": json.loads(row["call_graph_json"]),
            "execution_flow": json.loads(row["execution_flow_json"]),
            "files": json.loads(row["files_json"]),
            "created_at": row["created_at"],
        }
