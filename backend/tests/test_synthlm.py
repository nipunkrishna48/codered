"""SynthLM integration: analyst behaviour, failure modes and the HTTP surface.

The vendored analyst is tested the way the original project tests it (real index
built from a temp repository, deterministic routes, verified citations) plus the
platform seam: project scoping, workspace failures, provider outages and the
NDJSON event contract the UI consumes.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import httpx
import pytest

from app.synthlm import service
from app.synthlm import index as index_mod
from app.synthlm.guard import precheck
from app.synthlm.impact import impact_for
from app.synthlm.index import build_index, load_index, snippet
from app.synthlm.llm import verified_citations
from app.synthlm.retrieve import Retriever
from app.synthlm.runbook import build_runbook, compact_commands


FILES = {
    "README.md": "# Ledger Demo\n\nA tiny FastAPI service that stores treasury ledger entries.\n",
    "requirements.txt": "fastapi\nuvicorn\n",
    "main.py": (
        "from fastapi import FastAPI\n"
        "from app.api import create_entry\n\n"
        "app = FastAPI()\n\n"
        "@app.get('/')\n"
        "def root():\n"
        "    return {'ok': True}\n"
    ),
    "app/__init__.py": "",
    "app/store.py": (
        "class LedgerRepository:\n"
        "    def __init__(self, path):\n"
        "        self.path = path\n\n"
        "    def save_ledger(self, entry):\n"
        "        return entry\n\n"
        "    def load_ledger(self):\n"
        "        return []\n"
    ),
    "app/api.py": (
        "from app.store import LedgerRepository\n\n\n"
        "def create_entry(entry):\n"
        "    return LedgerRepository('db.json').save_ledger(entry)\n"
    ),
}


def _make_repo(tmp_path: Path, files: dict[str, str] | None = None) -> Path:
    root = tmp_path / "repo"
    for rel, text in (files or FILES).items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


@pytest.fixture(autouse=True)
def _isolate_state(tmp_path, monkeypatch):
    """Every test gets its own index directory and fresh in-process registries."""
    monkeypatch.setattr(index_mod, "DATA_DIR", tmp_path / "synthlm-index")
    monkeypatch.setattr(service, "_REGISTRY", {})
    monkeypatch.setattr(service, "LLM_STATE", {"config": {}})
    yield


def _offline_health(model: str = "synthlm") -> dict:
    return {"online": False, "models": [], "model_present": False, "model": model}


def _stub_model(text: str, prompt_tokens: int = 100, completion_tokens: int = 20):
    def fake_stream(messages, model="synthlm", num_predict=400):
        yield {"type": "token", "text": text}
        yield {"type": "stats", "prompt_tokens": prompt_tokens,
               "completion_tokens": completion_tokens, "model": model}
    return fake_stream


# --------------------------------------------------------------- analyst core
INDEXED_FILES = {"README.md", "main.py", "app/api.py", "app/store.py"}


def test_index_builds_symbols_and_persists(tmp_path):
    root = _make_repo(tmp_path)
    built = build_index(str(root))

    assert {f["rel"] for f in built["files"]} == INDEXED_FILES
    assert built["stats"]["symbols"] >= 3
    assert built["stats"]["index_tokens"] > 0
    assert built["build_ms"] >= 0

    cached = load_index(str(root))
    assert cached is not None and cached["root"] == built["root"]
    assert cached["stats"]["chunks"] == built["stats"]["chunks"]


def test_run_question_is_answered_without_the_model(tmp_path):
    root = _make_repo(tmp_path)
    events = list(service.chat_events("p-run", str(root), "how do I run this project?"))

    kinds = [e["type"] for e in events]
    assert kinds == ["meta", "token", "done"]
    assert events[0]["mode"] == "deterministic"
    assert events[0]["sent_tokens"] == 0
    answer = events[-1]["answer"]
    assert "pip install -r requirements.txt" in answer
    assert "uvicorn main:app --reload" in answer
    assert events[-1]["prompt_tokens"] == 0


def test_write_request_is_refused_before_retrieval(tmp_path):
    root = _make_repo(tmp_path)
    built = build_index(str(root))
    retriever = Retriever(built)
    runbook = build_runbook(str(root))
    got = precheck("delete app/store.py", built, retriever, runbook,
                   compact_commands(runbook))

    assert got is not None and got["intent"] == "guard"
    assert "read-only" in got["answer"]


def test_citations_are_verified_against_the_index(tmp_path):
    root = _make_repo(tmp_path)
    built = build_index(str(root))

    good = verified_citations("`app/store.py:5` saves the entry.", built)
    assert good and good[0]["ok"] is True

    bad = verified_citations("`app/ghost.py:9` saves the entry.", built)
    assert bad and bad[0]["ok"] is False


def test_impact_lists_callers(tmp_path):
    root = _make_repo(tmp_path)
    built = build_index(str(root))
    pack = impact_for(built, "app/store.py", Retriever(built))

    assert pack is not None
    assert pack["target"] == "app/store.py"
    assert "app/api.py" in pack["answer"]
    assert any(c["path"] == "app/api.py" for c in pack["citations"])


def test_snippet_reads_lines_and_blocks_traversal(tmp_path):
    root = _make_repo(tmp_path)
    built = build_index(str(root))
    (tmp_path / "secret.txt").write_text("classified\n", encoding="utf-8")

    assert "save_ledger" in snippet(built, "app/store.py", 1, 8)["text"]
    with pytest.raises(ValueError):
        snippet(built, "../secret.txt", 1, 1)
    with pytest.raises(FileNotFoundError):
        snippet(built, "app/missing.py", 1, 1)


def test_unanswerable_question_refuses_instead_of_guessing(tmp_path):
    root = _make_repo(tmp_path)
    got = service.ask_collect("p-miss", str(root), "where is the quantum flux capacitor?")

    assert got["grounded"] is True
    assert got["answer"].startswith("NOT_IN_CONTEXT")
    assert got["mode"] == "deterministic"


def test_model_answer_is_cited_and_counted(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    monkeypatch.setattr(service, "health", _offline_health)
    monkeypatch.setattr(service, "stream_chat",
                        _stub_model("`app/store.py:5` holds the ledger persistence."))

    got = service.ask_collect("p-model", str(root), "where is the ledger persistence code?")

    assert got["mode"] == "model"
    assert got["grounded"] is True
    assert got["citations"][0]["path"] == "app/store.py"
    assert got["sent_tokens"] > 0


def test_ungrounded_answer_triggers_one_repair(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    monkeypatch.setattr(service, "health", _offline_health)
    monkeypatch.setattr(service, "stream_chat", _stub_model("The ledger is probably fine."))
    monkeypatch.setattr(service, "repair_answer",
                        lambda question, context, model="synthlm":
                        "`app/store.py:5` holds `save_ledger`.")

    events = list(service.chat_events("p-repair", str(root), "where is the ledger persistence code?"))
    kinds = [e["type"] for e in events]

    assert "repairing" in kinds and "replace" in kinds
    done = next(e for e in events if e["type"] == "done")
    assert done["grounded"] is True
    assert done["answer"].startswith("`app/store.py:5`")


def test_model_outage_yields_an_error_event_not_a_crash(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    monkeypatch.setattr(service, "health", _offline_health)

    def boom(messages, model="synthlm", num_predict=400):
        raise ConnectionError("ollama is down")
        yield  # pragma: no cover - generator contract

    monkeypatch.setattr(service, "stream_chat", boom)
    events = list(service.chat_events("p-down", str(root), "where is the ledger persistence code?"))

    assert events[0]["type"] == "meta"
    assert events[-1]["type"] == "error"
    assert "ollama is down" in events[-1]["message"]


def test_stale_files_are_reindexed(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    analyst = service.get_analyst("p-stale", str(root))
    first = analyst.load()

    target = root / "app" / "store.py"
    bumped = target.stat().st_mtime + 30
    os.utime(target, (bumped, bumped))
    second = analyst.load()

    assert second is not first
    assert second["stats"]["files"] == first["stats"]["files"]


def test_projects_get_independent_analysts(tmp_path):
    root_a = _make_repo(tmp_path / "a")
    root_b = _make_repo(tmp_path / "b", {"README.md": "# Other\n", "main.py": "print(1)\n"})

    a = service.get_analyst("p-a", str(root_a))
    b = service.get_analyst("p-b", str(root_b))

    assert a is not b and a.root != b.root
    assert a.load()["stats"]["files"] != b.load()["stats"]["files"]


def test_connected_llm_gets_deterministic_run_answer_from_synthlm(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    monkeypatch.setattr(service, "health", _offline_health)
    monkeypatch.setattr(service, "stream_chat",
                        _stub_model("`app/store.py:5` holds the ledger persistence."))
    calls = {"n": 0}

    def fake_big(cfg, messages):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"answer": "ASK_SLM: how do I run this project?", "prompt_tokens": 10}
        return {"answer": "Install with `pip install -r requirements.txt`, then start with "
                          "`uvicorn main:app --reload`.", "prompt_tokens": 20}

    monkeypatch.setattr(service, "call_big_llm", fake_big)
    monkeypatch.setitem(service.LLM_STATE, "config",
                        {"kind": "ollama", "base_url": "http://example:11434",
                         "model": "big", "api_key": ""})

    events = list(service.drive("p-conn-run", str(root), "how do I run this project locally?"))
    kinds = [e["type"] for e in events]
    slm_event = next(e for e in events if e["type"] == "slm")
    done = events[-1]

    assert "ask" in kinds and "slm" in kinds
    assert "pip install -r requirements.txt" in slm_event["answer"]
    assert "uvicorn main:app --reload" in slm_event["answer"]
    assert done["type"] == "done" and done["slm_calls"] == 1
    assert "pip install -r requirements.txt" in done["answer"]


def test_connected_forces_consultation_when_driver_answers_directly(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    monkeypatch.setattr(service, "health", _offline_health)
    monkeypatch.setattr(service, "stream_chat",
                        _stub_model("`app/store.py:5` holds the ledger persistence."))
    calls = {"n": 0}

    def fake_big(cfg, messages):
        calls["n"] += 1
        if calls["n"] == 1:
            # Driver ignores instructions and answers from general knowledge.
            return {"answer": "Just clone the repo and run whatever start script exists.",
                    "prompt_tokens": 10}
        return {"answer": "Install with `pip install -r requirements.txt`, then run with "
                          "`uvicorn main:app --reload`.", "prompt_tokens": 20}

    monkeypatch.setattr(service, "call_big_llm", fake_big)
    monkeypatch.setitem(service.LLM_STATE, "config",
                        {"kind": "ollama", "base_url": "http://example:11434",
                         "model": "big", "api_key": ""})

    events = list(service.drive("p-conn-force", str(root), "how do I run this project?"))
    kinds = [e["type"] for e in events]
    done = events[-1]

    assert "ask" in kinds and "slm" in kinds
    assert done["type"] == "done" and done["slm_calls"] == 1
    assert "uvicorn main:app --reload" in done["answer"]


def test_connected_llm_unreachable_yields_error_event(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    monkeypatch.setattr(service, "health", _offline_health)

    def boom(cfg, messages):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(service, "call_big_llm", boom)
    monkeypatch.setitem(service.LLM_STATE, "config",
                        {"kind": "ollama", "base_url": "http://example:11434",
                         "model": "big", "api_key": ""})

    events = list(service.drive("p-conn-down", str(root), "where is the ledger code?"))

    assert events[-1]["type"] == "error" and events[-1]["stage"] == "big-llm"
    assert "connection refused" in events[-1]["message"]


def test_report_carries_the_full_training_record():
    report = service.report()

    assert report["after"]["path_acc"] == 0.958
    assert report["before"]["path_acc"] == 0.625
    assert report["after_kinds"]["symbol"]["path_acc"] == 0.941
    assert report["unseen"]["pipeline_all"] == {"n": 95, "acc": 0.863}
    assert report["unseen"]["pipeline_grounded"] == 95
    assert report["live"]["n"] == 47
    assert report["training"]["dataset_rows"] == 553
    assert report["training"]["loss"] == "1.94 -> 0.32"
    assert "29.93M" in report["training"]["trainable"]


def test_drive_requires_a_connected_model(tmp_path):
    root = _make_repo(tmp_path)
    events = list(service.drive("p-drive", str(root), "where is the ledger persistence code?"))

    assert events[0]["type"] == "connected"
    assert events[-1]["type"] == "error" and events[-1]["stage"] == "config"


def test_drive_subagent_mode_prepares_a_packet(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    monkeypatch.setattr(service, "health", _offline_health)
    monkeypatch.setattr(service, "stream_chat",
                        _stub_model("`app/store.py:5` holds the ledger persistence."))
    monkeypatch.setitem(service.LLM_STATE, "config",
                        {"kind": "subagent", "base_url": "", "model": "coder", "api_key": ""})

    events = list(service.drive("p-drive2", str(root), "where is the ledger persistence code?"))
    kinds = [e["type"] for e in events]

    assert "slm" in kinds and "packet" in kinds
    assert events[-1]["type"] == "done" and events[-1]["mode"] == "packet"


def test_drive_stops_on_repeated_questions_and_never_returns_empty(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    monkeypatch.setattr(service, "health", _offline_health)
    monkeypatch.setattr(service, "stream_chat",
                        _stub_model("`app/store.py:5` holds the ledger persistence."))
    monkeypatch.setattr(service, "call_big_llm",
                        lambda cfg, messages: {"answer": "ASK_SLM: where is the ledger "
                                                         "persistence code?", "prompt_tokens": 10})
    monkeypatch.setitem(service.LLM_STATE, "config",
                        {"kind": "ollama", "base_url": "http://example:11434",
                         "model": "small", "api_key": ""})

    events = list(service.drive("p-drive3", str(root), "where is the ledger persistence code?"))
    done = events[-1]

    assert done["type"] == "done"
    assert done["slm_calls"] == 1
    assert done["answer"].startswith("The larger model returned no closing summary")
    assert done["grounded"] is True
    assert done["citations"][0]["path"] == "app/store.py"


def test_annotate_tree_uses_the_model_and_caches(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    calls = {"n": 0}

    def fake_stream(messages, model="synthlm", num_predict=80):
        calls["n"] += 1
        yield {"type": "token", "text": "Application package holding the ledger store."}

    monkeypatch.setattr(service, "llm_messages_stream", fake_stream)
    first = service.annotate_tree("p-notes", str(root))
    second = service.annotate_tree("p-notes", str(root))

    assert first["notes"]["app"].startswith("Application package")
    assert first["cached"] is False and second["cached"] is True
    assert calls["n"] == 1


def test_selftest_runs_every_probe_question(tmp_path, monkeypatch):
    root = _make_repo(tmp_path)
    monkeypatch.setattr(service, "health", _offline_health)
    monkeypatch.setattr(service, "stream_chat",
                        _stub_model("`app/store.py:5` holds the ledger persistence."))

    result = service.run_selftest("p-selftest", str(root))

    assert result["total"] == len(service.SELFTEST_QUESTIONS) == 15
    assert all(row["error"] is None for row in result["rows"])
    assert result["grounded"] >= 1


def test_analyst_package_does_not_import_other_engines():
    package = Path(service.__file__).resolve().parent
    forbidden = ("app.analysis", "app.services.analyzer", "app.services.projection",
                 "project_intelligence")
    offenders = []
    for path in package.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        for name in forbidden:
            if f"from {name}" in source or f"import {name}" in source:
                offenders.append(f"{path.name}: {name}")
    assert offenders == []


def test_llm_config_hides_the_key_and_reports_offline(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "llm_ping", lambda cfg: (False, "unreachable in test"))
    got = service.set_llm_config("openai", "https://api.openai.com/v1", "gpt-test", "sk-secret")

    assert got["reachable"] is False
    assert got["configured"]["key_set"] is True
    assert "sk-secret" not in json.dumps(got["configured"])
    assert service.current_llm()["model"] == "gpt-test"

    service.LLM_STATE["config"] = {}
    assert service.current_llm() == {}


def test_loopback_ollama_base_maps_to_the_configured_host():
    assert service.ollama_base("http://127.0.0.1:11434") == service.OLLAMA_URL
    assert service.ollama_base("http://localhost:11434/") == service.OLLAMA_URL
    assert service.ollama_base("") == service.OLLAMA_URL
    assert service.ollama_base("http://gpu-box:11434") == "http://gpu-box:11434"


# ---------------------------------------------------------------- HTTP surface
@pytest.fixture
def api(tmp_path, monkeypatch):
    from app import database, main
    from app.services import workspace

    repos = tmp_path / "repos"
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.sqlite")
    monkeypatch.setattr(database, "REPOS_DIR", repos)
    monkeypatch.setattr(main, "REPOS_DIR", repos)
    monkeypatch.setattr(workspace, "REPOS_DIR", repos)
    database.init_db()

    root = _make_repo(tmp_path)
    database.upsert_project({
        "id": "proj-synthlm",
        "name": "Ledger Demo",
        "source_type": "zip",
        "source_url": None,
        "status": "completed",
        "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00",
        "root_path": str(root),
        "error_message": None,
        "is_demo": 0,
    })
    return main.app, root


def _client(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                             base_url="http://test", timeout=120)


def _ndjson(response: httpx.Response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def test_state_index_chat_and_last(api, monkeypatch):
    app, _root = api
    monkeypatch.setattr(service, "health", _offline_health)

    async def run():
        async with _client(app) as client:
            state = (await client.get("/api/projects/proj-synthlm/synthlm/state")).json()
            assert state["indexed"] is False
            assert state["model"]["online"] is False

            built = (await client.post("/api/projects/proj-synthlm/synthlm/index",
                                       json={"rebuild": False})).json()
            assert built["indexed"] is True and built["stats"]["files"] == len(INDEXED_FILES)

            tree = (await client.get("/api/projects/proj-synthlm/synthlm/tree")).json()
            assert {f["rel"] for f in tree["files"]} == INDEXED_FILES

            chat = await client.post("/api/projects/proj-synthlm/synthlm/chat",
                                     json={"question": "how do I run this project?"})
            assert chat.status_code == 200
            assert chat.headers["content-type"].startswith("application/x-ndjson")
            events = _ndjson(chat)
            assert [e["type"] for e in events] == ["meta", "token", "done"]

            last = (await client.get("/api/projects/proj-synthlm/synthlm/last")).json()
            assert last["question"] == "how do I run this project?"
            assert "uvicorn" in last["answer"]

    asyncio.run(run())


def test_snippet_handoff_check_and_report(api):
    app, _root = api

    async def run():
        async with _client(app) as client:
            await client.post("/api/projects/proj-synthlm/synthlm/index", json={})

            ok = await client.get("/api/projects/proj-synthlm/synthlm/snippet",
                                  params={"file_path": "app/store.py", "start": 1, "end": 4})
            assert ok.status_code == 200 and "LedgerRepository" in ok.json()["text"]

            escape = await client.get("/api/projects/proj-synthlm/synthlm/snippet",
                                      params={"file_path": "../secret.txt", "start": 1})
            assert escape.status_code == 400

            missing = await client.get("/api/projects/proj-synthlm/synthlm/snippet",
                                       params={"file_path": "app/missing.py", "start": 1})
            assert missing.status_code == 404

            pack = (await client.post("/api/projects/proj-synthlm/synthlm/handoff",
                                      json={"question": "where is the ledger?",
                                            "answer": "`app/store.py:1`"})).json()
            assert pack["markdown"] and pack["tokens"] > 0

            check = (await client.post("/api/projects/proj-synthlm/synthlm/check",
                                       json={"answer": "`app/store.py:1` holds it."})).json()
            assert check["grounded"] is True and check["ok_count"] == 1

            bad = (await client.post("/api/projects/proj-synthlm/synthlm/check",
                                     json={"answer": "`app/ghost.py:2` holds it."})).json()
            assert bad["grounded"] is False

            report = (await client.get("/api/projects/proj-synthlm/synthlm/report")).json()
            assert report["after"]["n"] == 55
            assert report["training"]["epochs"] == 2

    asyncio.run(run())


def test_missing_project_and_workspace_errors(api):
    app, root = api
    from app import database
    database.upsert_project({
        "id": "proj-noroot", "name": "Empty", "source_type": "zip", "source_url": None,
        "status": "completed", "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00", "root_path": str(root / "gone"),
        "error_message": None, "is_demo": 0,
    })
    (root / "gone").mkdir()

    async def run():
        async with _client(app) as client:
            assert (await client.get("/api/projects/nope/synthlm/state")).status_code == 404
            assert (await client.post("/api/projects/nope/synthlm/index", json={})).status_code == 404

    asyncio.run(run())


def test_index_reports_unavailable_workspace(api):
    app, root = api
    from app import database
    database.upsert_project({
        "id": "proj-deleted", "name": "Deleted", "source_type": "zip", "source_url": None,
        "status": "completed", "created_at": "2026-01-01T00:00:00+00:00",
        "updated_at": "2026-01-01T00:00:00+00:00", "root_path": str(root / "vanished"),
        "error_message": None, "is_demo": 0,
    })

    async def run():
        async with _client(app) as client:
            res = await client.post("/api/projects/proj-deleted/synthlm/index", json={})
            assert res.status_code == 409
            assert "unavailable" in res.json()["detail"]

    asyncio.run(run())


def test_chat_validates_input(api):
    app, _root = api

    async def run():
        async with _client(app) as client:
            empty = await client.post("/api/projects/proj-synthlm/synthlm/chat",
                                      json={"question": ""})
            assert empty.status_code == 422
            budget = await client.post("/api/projects/proj-synthlm/synthlm/chat",
                                       json={"question": "hi", "budget": 10})
            assert budget.status_code == 422

    asyncio.run(run())


def test_llm_endpoints_stay_offline_safe(api, monkeypatch):
    app, _root = api
    monkeypatch.setattr(service, "ollama_tags", lambda base: [{"name": "synthlm:latest",
                                                               "size_gb": 3.3}])
    monkeypatch.setattr(service, "llm_ping", lambda cfg: (False, "unreachable in test"))

    async def run():
        async with _client(app) as client:
            models = (await client.get("/api/projects/proj-synthlm/synthlm/llm/models")).json()
            assert models["ollama_models"][0]["name"] == "synthlm:latest"

            # SSRF gate: a non-Ollama provider may not point at loopback/http.
            blocked = await client.post("/api/projects/proj-synthlm/synthlm/llm/config",
                                        json={"kind": "openai", "base_url": "http://127.0.0.1:1",
                                              "model": "gpt-test", "api_key": "sk-live"})
            assert blocked.status_code == 400
            assert "sk-live" not in blocked.text

            cfg = (await client.post("/api/projects/proj-synthlm/synthlm/llm/config",
                                     json={"kind": "openai", "base_url": "https://api.openai.com/v1",
                                           "model": "gpt-test", "api_key": "sk-live"})).json()
            assert cfg["reachable"] is False
            assert "sk-live" not in json.dumps(cfg)
            assert service.current_llm("proj-synthlm")["model"] == "gpt-test"

            discover = await client.post("/api/projects/proj-synthlm/synthlm/llm/discover",
                                         json={"kind": "openai",
                                               "base_url": "http://127.0.0.1:1"})
            assert discover.status_code == 400

            gone = (await client.post("/api/projects/proj-synthlm/synthlm/llm/disconnect")).json()
            assert gone["ok"] is True
            assert service.current_llm("proj-synthlm") == {}
            assert service.current_llm() == {}

    asyncio.run(run())


def test_removed_tutor_and_pipeline_routes_are_gone(api):
    app, _root = api

    async def run():
        async with _client(app) as client:
            tutor = await client.post("/api/projects/proj-synthlm/chat",
                                      json={"question": "Where does execution begin?"})
            assert tutor.status_code == 404

            pipeline = await client.post("/api/projects/proj-synthlm/synthlm/pipeline",
                                         json={"question": "where is the ledger code?"})
            assert pipeline.status_code == 404

            stream = await client.post("/api/projects/proj-synthlm/synthlm/pipeline/stream",
                                       json={"question": "where is the ledger code?"})
            assert stream.status_code == 404

            paths = (await client.get("/openapi.json")).json()["paths"]
            assert "/api/projects/{project_id}/chat" not in paths
            assert not any("pipeline" in p for p in paths)

    asyncio.run(run())
