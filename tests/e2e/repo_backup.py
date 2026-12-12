"""Run one backup repo (pallets/flask) through the repo-loop battery."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repo_loop as rl  # noqa: E402

full_name = "pallets/flask"
pid = None
record = {"n": "5b", "repo": full_name, "blurb": "Python web framework (backup for psf/requests)",
          "url": f"https://github.com/{full_name}"}
try:
    t0 = time.time()
    proj = rl.req("POST", "/api/projects/github", {"url": f"https://github.com/{full_name}"}, timeout=900)
    pid = proj["id"]
    record["project_id"] = pid
    record["import_seconds"] = round(time.time() - t0, 1)
    summary = rl.req("GET", f"/api/projects/{pid}/analysis", timeout=120)
    record["analysis"] = {"files": summary.get("total_files"), "functions": summary.get("total_functions"),
                          "languages": [l.get("language") for l in (summary.get("languages") or [])]}
    t0 = time.time()
    state = rl.req("POST", f"/api/projects/{pid}/synthlm/index", {"rebuild": False}, timeout=600)
    record["index_seconds"] = round(time.time() - t0, 1)
    stats = state.get("stats") or {}
    commands = [c.get("cmd", "") for c in (state.get("commands", {}) or {}).get("commands", [])]
    record["synthlm_stats"] = {k: stats.get(k) for k in ("files", "symbols", "calls", "index_tokens")}
    record["runbook_commands"] = commands
    tree = rl.req("GET", f"/api/projects/{pid}/synthlm/tree", timeout=120)
    indexed_files = [f.get("rel", "") for f in (tree.get("files") or [])]
    record["indexed_files_sample"] = indexed_files[:8]
    rl.req("POST", f"/api/projects/{pid}/synthlm/llm/config",
           {"kind": "ollama", "base_url": "http://127.0.0.1:11434",
            "model": "qwen2.5-coder:3b-instruct-q4_K_M", "api_key": ""}, timeout=120)

    battery = {}
    ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat", {"question": "how do I run this project locally?", "budget": 1300})
    s, ans = rl.score_run(ev, commands, indexed_files)
    done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
    battery["run"] = {"score": s, "mode": done_ev.get("mode"), "grounded": done_ev.get("grounded"), "answer_head": ans[:300]}

    ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat", {"question": "What is the entry point of this project and what does it do? Cite the files.", "budget": 1300})
    s, ans = rl.score_model(ev, indexed_files)
    battery["entry_point"] = {"score": s, "answer_head": ans[:300]}

    ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat", {"question": "Which files contain the core logic of this project? Explain what each does, with citations.", "budget": 1300})
    s, ans = rl.score_model(ev, indexed_files)
    battery["core_logic"] = {"score": s, "answer_head": ans[:300]}

    ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat", {"question": "What breaks if I change the main entry point file?", "budget": 1300})
    done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
    ans = done_ev.get("answer", "") or ""
    s = (40 if done_ev.get("mode") == "deterministic" else 0) + (30 if any(f in ans for f in indexed_files) else 0) + (30 if done_ev.get("grounded") or done_ev.get("mode") == "deterministic" else 0)
    battery["impact"] = {"score": s, "mode": done_ev.get("mode"), "answer_head": ans[:300]}

    ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat", {"question": "What database does this project use to store seismic rendering tiles?", "budget": 1300})
    s, ans = rl.score_refusal(ev)
    battery["refusal"] = {"score": s, "answer_head": ans[:300]}

    ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/drive", {"question": "how do I run this project locally?", "budget": 1500})
    done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
    ans = done_ev.get("answer", "") or ""
    slm_calls = done_ev.get("slm_calls", 0) or 0
    s = (40 if slm_calls >= 1 else 0) + (30 if rl.cmd_in(ans, commands) else 0) + (20 if any(e.get("type") == "ask" for e in ev) else 0) + (10 if done_ev.get("grounded") else 0)
    battery["connected_run"] = {"score": s, "slm_calls": slm_calls, "grounded": done_ev.get("grounded"), "answer_head": ans[:300]}

    scores = [b["score"] for b in battery.values()]
    record["battery"] = battery
    record["repo_score"] = round(sum(scores) / len(scores), 1)
    print("flask score", record["repo_score"], {k: v["score"] for k, v in battery.items()})
except Exception as exc:
    record["error"] = f"{type(exc).__name__}: {exc}"
    record["repo_score"] = 0
    print("ERROR", record["error"])
finally:
    (rl.OUT / "repo-05b.json").write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
    if pid:
        rl.delete_workspace(pid)
        print("deleted", pid)
