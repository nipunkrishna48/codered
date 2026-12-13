"""Audit remediation: SSRF-gated provider URLs, per-project LLM config,
token gate, project deletion, GitHub slug strictness, and a scanner test
that runs on both POSIX and Windows."""

import asyncio
from pathlib import Path

import httpx
import pytest

from app import database
from app.analysis.scanner import scan_repository
from app.services.extractor import ExtractionError, parse_github_repo_slug
from app.synthlm import service


# ---------------------------------------------------------------- SSRF gate
@pytest.mark.parametrize("url", [
    "https://169.254.169.254/latest/meta-data",
    "https://10.0.0.5/v1",
    "https://192.168.1.20/v1",
    "https://[fd00::1]/v1",
])
def test_validate_llm_url_blocks_non_public_literals(url):
    with pytest.raises(ValueError):
        service.validate_llm_url(url, "openai")


def test_validate_llm_url_blocks_plain_http_and_embedded_credentials():
    with pytest.raises(ValueError):
        service.validate_llm_url("http://api.openai.com/v1", "openai")
    with pytest.raises(ValueError):
        service.validate_llm_url("https://user:pass@api.openai.com/v1", "openai")


def test_validate_llm_url_allows_loopback_ollama():
    assert service.validate_llm_url("http://127.0.0.1:11434", "ollama") == "http://127.0.0.1:11434"


def test_llm_config_is_scoped_per_project(monkeypatch):
    monkeypatch.setattr(service, "llm_ping", lambda cfg: (True, "ok"))
    service.disconnect_llm()
    service.disconnect_llm("proj-a")
    try:
        service.set_llm_config("openai", "https://api.openai.com/v1", "gpt-a", "k",
                               project_id="proj-a")
        assert service.current_llm("proj-a")["model"] == "gpt-a"
        assert service.current_llm("proj-b") == {}
        service.disconnect_llm("proj-a")
        assert service.current_llm("proj-a") == {}
    finally:
        service.disconnect_llm("proj-a")
        service.disconnect_llm()


# ------------------------------------------------------------- GitHub slug
def test_github_slug_rejects_page_paths():
    with pytest.raises(ExtractionError):
        parse_github_repo_slug("https://github.com/owner/repo/tree/main")
    with pytest.raises(ExtractionError):
        parse_github_repo_slug("owner/repo/issues/3")


def test_github_slug_accepts_repo_forms():
    assert parse_github_repo_slug("https://github.com/owner/repo") == ("owner", "repo")
    assert parse_github_repo_slug("https://github.com/owner/repo.git") == ("owner", "repo")
    assert parse_github_repo_slug("git@github.com:owner/repo.git") == ("owner", "repo")
    assert parse_github_repo_slug("owner/repo/") == ("owner", "repo")


# ------------------------------------------------------------------ scanner
def test_scanner_inventories_workspace_and_skips_secrets(tmp_path):
    (tmp_path / "main.py").write_text("print('hi')\n")
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "mod.py").write_text("x = 1\n")
    (tmp_path / ".gitignore").write_text("ignored.py\n")
    (tmp_path / "ignored.py").write_text("y = 2\n")
    (tmp_path / ".env").write_text("SECRET=1\n")

    with scan_repository(tmp_path) as scan:
        paths = {f.record.path for f in scan.files}
    assert paths == {"main.py", "pkg/mod.py"}


# ------------------------------------------------------- token gate + delete
@pytest.fixture
def api_client(tmp_path, monkeypatch):
    from app import main
    from app.services import workspace

    repos = tmp_path / "repos"
    repos.mkdir()
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.sqlite")
    monkeypatch.setattr(database, "REPOS_DIR", repos)
    monkeypatch.setattr(main, "REPOS_DIR", repos)
    monkeypatch.setattr(workspace, "REPOS_DIR", repos)
    database.init_db()
    return main, repos


def _client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                             base_url="http://test")


def test_token_gate_protects_api_but_not_health(api_client, monkeypatch):
    main, _repos = api_client
    monkeypatch.setattr(main, "API_TOKEN", "s3cret-token")

    async def run():
        async with _client(main.app) as client:
            assert (await client.get("/api/health")).status_code == 200
            assert (await client.get("/api/projects")).status_code == 401
            assert (await client.get("/api/projects",
                                     headers={"Authorization": "Bearer wrong"})).status_code == 401
            ok = await client.get("/api/projects",
                                  headers={"Authorization": "Bearer s3cret-token"})
            assert ok.status_code == 200

    asyncio.run(run())


def test_delete_project_removes_row_and_workspace(api_client):
    main, repos = api_client
    workspace_dir = repos / "proj-1"
    workspace_dir.mkdir()
    (workspace_dir / "a.py").write_text("x = 1\n")
    database.upsert_project({
        "id": "proj-1", "name": "Demo", "source_type": "upload", "source_url": None,
        "status": "completed", "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z", "root_path": str(workspace_dir),
        "error_message": None, "is_demo": False,
    })

    async def run():
        async with _client(main.app) as client:
            resp = await client.delete("/api/projects/proj-1")
            assert resp.status_code == 200
            assert (await client.delete("/api/projects/proj-1")).status_code == 404

    asyncio.run(run())
    assert database.get_project("proj-1") is None
    assert not workspace_dir.exists()
