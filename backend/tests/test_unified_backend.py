"""Integration boundaries: real uploads, stored legacy rows and canonical projections."""

import asyncio
import io
import json
import os
import sqlite3
import subprocess
import sys
import zipfile
from hashlib import sha256
from pathlib import Path

import httpx
import pytest

from app import database
from app.analysis.contracts import AnalysisBundle
from app.analysis.identity import canonical_json
from app.services.extractor import ExtractionError, safe_extract_zip_bytes
from app.services.projection import project_graph
from app.services.workspace import read_project_file
from project_intelligence.services.pipeline import inspect_manifest_inventory


BACKEND = Path(__file__).resolve().parents[1]
HANDOFF = BACKEND.parent / "docs/examples/m5-analysis-bundle.json"


def _zip(files: dict[str, str | bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    from app import main
    from app.services import workspace

    repos = tmp_path / "repos"
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.sqlite")
    monkeypatch.setattr(database, "REPOS_DIR", repos)
    monkeypatch.setattr(main, "REPOS_DIR", repos)
    monkeypatch.setattr(workspace, "REPOS_DIR", repos)
    database.init_db()
    return main.app


def _async_client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                             base_url="http://test")


def test_upload_workflow_impact_and_navigation(tmp_path):
    subprocess.run([sys.executable, "-B", str(BACKEND / "tests/integration_demo.py")],
                   env={**os.environ, "PYTHONPATH": str(BACKEND), "TMPDIR": str(tmp_path)},
                   cwd=tmp_path, check=True)
    assert not list(tmp_path.iterdir())


def test_projection_preserves_bundle_and_omits_uncertainty():
    bundle = AnalysisBundle.model_validate_json(HANDOFF.read_bytes())
    before = bundle.model_dump_json()
    graph, _, origins = project_graph(bundle, [])
    assert bundle.model_dump_json() == before
    uncertain = {e.id for e in bundle.edges if e.status != "resolved" or e.attrs.dependencyKind == "external"}
    assert any(n.attrs.placeholderKind == "knownExternal" for n in bundle.nodes)
    assert not uncertain.intersection(e.id for e in graph.edges)
    assert not uncertain.intersection(key for keys in origins.values() for key in keys)
    bundle.edges[0].id = "incorrect"
    with pytest.raises(ValueError):
        project_graph(bundle, [])


def test_projection_documents_java_loss_without_canonical_data_loss():
    bundle = AnalysisBundle.model_validate_json(HANDOFF.read_bytes())
    before = bundle.model_dump_json()
    packages = {n.id for n in bundle.nodes if n.type == "PACKAGE"}
    interfaces = {n.id for n in bundle.nodes if n.type == "INTERFACE"}
    implements = {e.id for e in bundle.edges if e.type == "IMPLEMENTS"}
    assert packages and interfaces and implements

    graph, _, _ = project_graph(bundle, [])
    assert bundle.model_dump_json() == before
    assert not ({n.type for n in graph.nodes} & {"package", "interface"})
    assert not any(e.type == "IMPLEMENTS" for e in graph.edges)
    projected = {n.id for n in graph.nodes}
    assert all(e.source in projected and e.target in projected for e in graph.edges)

    parents = {e.targetId: e.sourceId for e in bundle.edges if e.type == "CONTAINS"}
    projected_types = {n.id: n.type for n in graph.nodes}

    def has_projected_package_ancestor(node_id: str) -> bool:
        while node_id in parents:
            node_id = parents[node_id]
            if projected_types.get(node_id) == "package":
                return True
        return False

    assert any(not has_projected_package_ancestor(n.id) for n in graph.nodes
               if n.type in {"class", "method"} and n.language == "Java")


def test_partial_manifests_do_not_hide_valid_siblings():
    findings = inspect_manifest_inventory({"ui/package.json": '{"dependencies":{"react":"18"}}',
                                          "api/pyproject.toml": "invalid toml"})
    assert findings["diagnostics"] == [{"code": "INVALID_MANIFEST", "file": "api/pyproject.toml"}]
    assert findings["frameworks"][0]["evidence"] == ["ui/package.json: react"]


def test_snapshot_navigation_denies_replaced_links_and_changed_ignore_rules(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    file = root / "main.py"
    file.write_bytes(b"pass\n")
    nodes = [{"type": "file", "file_path": "main.py", "metadata": {"sha256": sha256(b"pass\n").hexdigest()}}]
    assert read_project_file(root, "main.py", nodes, unified=True) == ("pass\n", "Python")
    (root / ".gitignore").write_text("main.py\n")
    with pytest.raises(FileNotFoundError):
        read_project_file(root, "main.py", nodes, unified=True)
    (root / ".gitignore").unlink()
    file.rename(root / "other.py")
    file.symlink_to(root / "other.py")
    with pytest.raises(FileNotFoundError):
        read_project_file(root, "main.py", nodes, unified=True)


def test_link_archive_rejection_marks_project_failed_without_workspace(api_client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("main.py", "pass\n")
        link = zipfile.ZipInfo("link")
        link.external_attr = 0o120777 << 16
        archive.writestr(link, "main.py")

    async def run():
        async with _async_client(api_client) as client:
            response = await client.post("/api/projects/upload",
                                         files={"file": ("link.zip", buffer.getvalue())})
            assert response.status_code == 400
            assert "link or special file" in response.json()["detail"]
            project = database.list_projects()[0]
            assert project["status"] == "failed"
            assert not Path(project["root_path"]).exists()

    asyncio.run(run())


def test_archive_rejection_leaves_no_partial_workspace(tmp_path):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("normal.py", "pass")
        link = zipfile.ZipInfo("link")
        link.external_attr = 0o120777 << 16
        z.writestr(link, "normal.py")
    with pytest.raises(ExtractionError):
        safe_extract_zip_bytes(buffer.getvalue(), tmp_path / "project")
    assert not list(tmp_path.iterdir())


def test_additive_storage_and_corruption_detection(tmp_path, monkeypatch):
    db = tmp_path / "pre-i1.sqlite"
    monkeypatch.setattr(database, "DB_PATH", db)
    monkeypatch.setattr(database, "REPOS_DIR", tmp_path / "repos")
    with sqlite3.connect(db) as conn:
        conn.execute("""CREATE TABLE analyses (project_id TEXT PRIMARY KEY, summary_json TEXT NOT NULL,
            graph_json TEXT NOT NULL, dependencies_json TEXT NOT NULL, call_graph_json TEXT NOT NULL,
            execution_flow_json TEXT NOT NULL, files_json TEXT NOT NULL, created_at TEXT NOT NULL)""")
        conn.execute("INSERT INTO analyses VALUES ('old','{\"old\":true}','{}','{}','{}','{}','{}','then')")
    database.init_db()
    assert database.get_analysis_blob("old")["summary"] == {"old": True}
    assert database.get_artifact("old") is None
    bundle = AnalysisBundle.model_validate_json(HANDOFF.read_bytes())
    database.upsert_project(dict(id="new", name="new", source_type="zip", source_url=None, status="processing",
                                 created_at="now", updated_at="now", root_path="test", error_message=None))
    summary = {"source_snapshot_id": bundle.snapshotId}
    with pytest.raises(ValueError, match="snapshot"):
        database.save_analysis("new", summary, {}, {}, {}, {}, {}, "now", bundle, {"sourceSnapshotId": "wrong"})
    assert database.get_analysis_blob("new") is None
    database.save_analysis("new", summary, {}, {}, {}, {}, {}, "now", bundle, {"sourceSnapshotId": bundle.snapshotId})
    assert AnalysisBundle.model_validate_json(database.get_artifact("new")) == bundle
    with sqlite3.connect(db) as conn:
        conn.execute("UPDATE source_artifacts SET bundle='{}' WHERE project_id='new'")
    with pytest.raises(ValueError, match="checksum"):
        database.get_artifact("new")


def test_demo_ingestion_and_canonical_retrieval(api_client):
    async def run():
        async with _async_client(api_client) as client:
            response = await client.post("/api/projects/demo")
            assert response.status_code == 200, response.text
            project = response.json()
            assert project["status"] == "completed"
            prefix = f"/api/projects/{project['id']}"
            summary = (await client.get(f"{prefix}/analysis")).json()
            assert summary["engine"] == "unified-i1"
            assert summary["analysis_status"] in {"completed", "partial"}
            bundle = AnalysisBundle.model_validate_json((await client.get(f"{prefix}/analysis-bundle")).content)
            intelligence = (await client.get(f"{prefix}/intelligence")).json()
            assert bundle.files
            assert bundle.snapshotId == intelligence["sourceSnapshotId"] == summary["source_snapshot_id"]

    asyncio.run(run())


def test_zip_ingestion_retrieval_and_post_analysis_mutation(api_client):
    archive = _zip({"main.py": "def greet():\n    return 'hi'\n\ngreet()\n"})

    async def run():
        async with _async_client(api_client) as client:
            response = await client.post("/api/projects/upload", files={"file": ("fixture.zip", archive)})
            assert response.status_code == 200, response.text
            project = response.json()
            prefix = f"/api/projects/{project['id']}"
            summary = (await client.get(f"{prefix}/analysis")).json()
            assert summary["source_files"] == 1
            bundle = AnalysisBundle.model_validate_json((await client.get(f"{prefix}/analysis-bundle")).content)
            intelligence = (await client.get(f"{prefix}/intelligence")).json()
            assert bundle.snapshotId == intelligence["sourceSnapshotId"] == summary["source_snapshot_id"]
            root = Path(database.get_project(project["id"])["root_path"])
            (root / "main.py").write_bytes(b"# changed after analysis\n")
            assert (await client.get(f"{prefix}/files/content", params={"file_path": "main.py"})).status_code == 409
            # The canonical snapshot remains retrievable after source mutation.
            assert (await client.get(f"{prefix}/analysis-bundle")).json()["snapshotId"] == bundle.snapshotId

    asyncio.run(run())


def test_github_ingestion_with_controlled_archive(api_client, monkeypatch):
    from app import main

    archive = _zip({"lib.py": "def work():\n    return 1\n"})

    async def download(url, dest, branch=None):
        safe_extract_zip_bytes(archive, dest)
        return "fixture/repo"

    monkeypatch.setattr(main, "download_github_repo", download)

    async def run():
        async with _async_client(api_client) as client:
            response = await client.post("/api/projects/github",
                                         json={"url": "https://github.com/fixture/repo"})
            assert response.status_code == 200, response.text
            project = response.json()
            assert project["status"] == "completed"
            summary = (await client.get(f"/api/projects/{project['id']}/analysis")).json()
            assert summary["engine"] == "unified-i1"
            assert summary["source_files"] == 1

    asyncio.run(run())


def test_failed_analysis_is_redacted_and_unavailable(api_client, monkeypatch):
    from app import main

    def fail(*args, **kwargs):
        raise RuntimeError("sensitive workspace detail")

    monkeypatch.setattr(main, "analyze_workspace", fail)

    async def run():
        async with _async_client(api_client) as client:
            response = await client.post("/api/projects/upload",
                                         files={"file": ("failed.zip", _zip({"main.py": "pass\n"}))})
            assert response.status_code == 500
            project = database.list_projects()[0]
            assert project["status"] == "failed"
            assert project["error_message"] == "Unified analysis failed (RuntimeError)."
            assert "sensitive" not in project["error_message"]
            assert (await client.get(f"/api/projects/{project['id']}/graph")).status_code == 409
            assert (await client.get(f"/api/projects/{project['id']}/analysis-bundle")).status_code == 409
            database.upsert_project(dict(id="pending", name="pending", source_type="zip", source_url=None,
                                         status="processing", created_at="now", updated_at="now",
                                         root_path="pending", error_message=None))
            assert (await client.get("/api/projects/pending/graph")).status_code == 409

    asyncio.run(run())


def test_display_only_repository_reports_no_supported_sources(api_client):
    archive = _zip({"index.html": "<p>hi</p>\n", "style.css": "p{}\n", "README.md": "readme\n"})

    async def run():
        async with _async_client(api_client) as client:
            response = await client.post("/api/projects/upload", files={"file": ("display.zip", archive)})
            assert response.status_code == 200, response.text
            project = response.json()
            prefix = f"/api/projects/{project['id']}"
            summary = (await client.get(f"{prefix}/analysis")).json()
            assert summary["analysis_status"] == "partial"
            assert summary["source_files"] == 0
            bundle = AnalysisBundle.model_validate_json((await client.get(f"{prefix}/analysis-bundle")).content)
            assert bundle.files == []
            assert "NO_SUPPORTED_SOURCES" in {d.code for d in bundle.diagnostics}
            intelligence = (await client.get(f"{prefix}/intelligence")).json()
            assert intelligence["analysisStatus"] == "partial"

    asyncio.run(run())


def test_source_analysis_states_are_distinguished(api_client):
    cases = [
        ("unsupported.zip", {"native.rs": "fn main() {}\n"}, 1, "partial", True),
        ("broken.zip", {"broken.py": "def broken(:\n    pass\n"}, 1, "partial", False),
        ("clean.zip", {"ok.py": "def ok():\n    return 1\n"}, 1, "completed", False),
    ]

    async def run():
        async with _async_client(api_client) as client:
            for name, files, source_files, status, no_sources in cases:
                response = await client.post("/api/projects/upload",
                                             files={"file": (name, _zip(files))})
                assert response.status_code == 200, response.text
                project = response.json()
                prefix = f"/api/projects/{project['id']}"
                summary = (await client.get(f"{prefix}/analysis")).json()
                assert summary["source_files"] == source_files
                assert summary["analysis_status"] == status
                bundle = AnalysisBundle.model_validate_json(
                    (await client.get(f"{prefix}/analysis-bundle")).content)
                assert ("NO_SUPPORTED_SOURCES" in {d.code for d in bundle.diagnostics}) is no_sources
                if no_sources:
                    assert not any(f.parseStatus in {"parsed", "partial"} for f in bundle.files)

    asyncio.run(run())


def test_intelligence_checksum_and_cross_artifact_snapshot(api_client):
    bundle = AnalysisBundle.model_validate_json(HANDOFF.read_bytes())
    project_id = "integrity"
    database.upsert_project(dict(id=project_id, name="integrity", source_type="zip", source_url=None,
                                 status="processing", created_at="now", updated_at="now",
                                 root_path="test", error_message=None))
    summary = {"source_snapshot_id": bundle.snapshotId}
    intelligence = {"sourceSnapshotId": bundle.snapshotId, "analysisStatus": "partial"}
    database.save_analysis(project_id, summary, {}, {}, {}, {}, {}, "now", bundle, intelligence)
    assert database.get_artifact(project_id, intelligence=True)["sourceSnapshotId"] == bundle.snapshotId

    with sqlite3.connect(database.DB_PATH) as conn:
        conn.execute("UPDATE source_artifacts SET intelligence='{}' WHERE project_id=?", (project_id,))
    with pytest.raises(ValueError, match="intelligence checksum"):
        database.get_artifact(project_id, intelligence=True)

    mismatched = {"sourceSnapshotId": "source:" + "0" * 64, "analysisStatus": "partial"}
    raw = json.dumps(mismatched, sort_keys=True, separators=(",", ":"))
    with sqlite3.connect(database.DB_PATH) as conn:
        conn.execute("UPDATE source_artifacts SET intelligence=?, intelligence_digest=? WHERE project_id=?",
                     (raw, sha256(raw.encode()).hexdigest(), project_id))
    with pytest.raises(ValueError, match="intelligence source snapshot"):
        database.get_artifact(project_id, intelligence=True)

    with sqlite3.connect(database.DB_PATH) as conn:
        conn.execute("UPDATE analyses SET summary_json=? WHERE project_id=?",
                     (json.dumps({"source_snapshot_id": "source:" + "1" * 64}), project_id))
    with pytest.raises(ValueError, match="summary source snapshot"):
        database.get_artifact(project_id)

    async def run():
        async with _async_client(api_client) as client:
            response = await client.get(f"/api/projects/{project_id}/analysis-bundle")
            assert response.status_code == 500
            assert response.json()["detail"] == "Stored analysis artifact failed integrity validation."

    asyncio.run(run())


def test_legacy_source_artifact_without_intelligence_digest_remains_readable(tmp_path, monkeypatch):
    db = tmp_path / "legacy.sqlite"
    monkeypatch.setattr(database, "DB_PATH", db)
    monkeypatch.setattr(database, "REPOS_DIR", tmp_path / "repos")
    bundle = AnalysisBundle.model_validate_json(HANDOFF.read_bytes())
    raw = canonical_json(bundle)
    intelligence = json.dumps({"sourceSnapshotId": bundle.snapshotId})
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE projects (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO projects VALUES ('legacy')")
        conn.execute("""CREATE TABLE source_artifacts (project_id TEXT PRIMARY KEY, bundle TEXT NOT NULL,
                        digest TEXT NOT NULL, intelligence TEXT NOT NULL)""")
        conn.execute("INSERT INTO source_artifacts VALUES (?, ?, ?, ?)",
                     ("legacy", raw, sha256(raw.encode()).hexdigest(), intelligence))
    database.init_db()
    assert database.get_artifact("legacy") == raw
    assert database.get_artifact("legacy", intelligence=True)["sourceSnapshotId"] == bundle.snapshotId
