"""17-repo evaluation loop for CodeAtlas Intel + SynthLM.

For each repo: import through the app's GitHub flow (real analyzer path),
index with SynthLM, run a deep-question battery, score /100, write a
per-repo JSON record, then DELETE the extracted workspace + synthlm index
from disk to save space before fetching the next repo.

Run:  python tests/e2e/repo_loop.py
Logs: docs/repo-eval/progress.log ; per-repo: docs/repo-eval/repo-<nn>.json
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8001"
REPO_ROOT = Path(__file__).resolve().parents[2]
OUT = REPO_ROOT / "docs" / "repo-eval"
OUT.mkdir(parents=True, exist_ok=True)
LOG = OUT / "progress.log"

REPOS = [
    ("meyfa/CobolCraft", "COBOL game server"),
    ("jmsdnns/webbol", "COBOL web server"),
    ("azac/cobol-on-wheelchair", "COBOL web framework"),
    ("pallets/click", "Python CLI framework"),
    ("psf/requests", "Python HTTP client"),
    ("encode/httpx", "Python HTTP client (modern)"),
    ("axios/axios", "JS HTTP client"),
    ("expressjs/express", "JS web framework"),
    ("gorilla/mux", "Go router"),
    ("spf13/cobra", "Go CLI framework"),
    ("antirez/linenoise", "C tiny line-editing library"),
    ("jarro2783/cxxopts", "C++ header-only options parser"),
    ("google/gson", "Java JSON library"),
    ("serde-rs/json", "Rust JSON library"),
    ("json5/json5", "JS JSON5 parser"),
    ("rupa/z", "shell directory jumper"),
    ("SwiftyJSON/SwiftyJSON", "Swift JSON library"),
]
BACKUPS = ["pallets/flask", "go-yaml/yaml", "BurntSushi/toml", "guzzle/promises"]


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def req(method, path, body=None, timeout=600):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def req_ndjson(path, body, timeout=900):
    data = json.dumps(body).encode()
    r = urllib.request.Request(
        BASE + path, data=data, method="POST",
        headers={"Content-Type": "application/json"},
    )
    events = []
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if line:
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return events


def head_exists(full_name: str) -> bool:
    for branch in ("main", "master"):
        url = f"https://codeload.github.com/{full_name}/zip/refs/heads/{branch}"
        r = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "codered-eval"})
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                return resp.status == 200
        except Exception:
            continue
    return False


def delete_workspace(pid: str) -> None:
    for sub in ("repos", "synthlm-index"):
        target = REPO_ROOT / "backend" / "data" / sub / pid
        if target.exists():
            shutil.rmtree(target, ignore_errors=True)


def cmd_in(text: str, commands: list[str]) -> bool:
    return any(c and c in text for c in commands)


def score_run(events, commands, indexed_files):
    done = next((e for e in reversed(events) if e.get("type") == "done"), {})
    answer = done.get("answer", "") or ""
    score = 0
    if cmd_in(answer, commands):
        score += 60
    elif re.search(r"pip install|npm|yarn|pnpm|go run|go build|cargo|make |python|node |java |uvicorn|flask|dotnet|mvn|gradle", answer):
        score += 30
    if done.get("mode") == "deterministic":
        score += 20
    if done.get("grounded") or done.get("mode") == "deterministic":
        score += 20
    return score, answer


def score_model(events, indexed_files):
    done = next((e for e in reversed(events) if e.get("type") == "done"), {})
    answer = done.get("answer", "") or ""
    score = 0
    if done.get("grounded"):
        score += 40
    cites = done.get("citations") or []
    if any(c.get("ok") for c in cites):
        score += 30
    if len(answer) > 200:
        score += 20
    if any(f in answer for f in indexed_files):
        score += 10
    return score, answer


def score_refusal(events):
    done = next((e for e in reversed(events) if e.get("type") == "done"), {})
    answer = (done.get("answer", "") or "")
    low = answer.lower()
    refusalish = any(m in low for m in (
        "not_in_context", "not in this", "no evidence", "not present",
        "does not appear", "no such", "not covered", "nothing in",
        "isn't in", "is not in", "no mention", "cannot find", "not found in",
    ))
    wrong_cites = [c for c in (done.get("citations") or []) if c.get("ok")]
    score = 0
    if refusalish:
        score += 70
    if not wrong_cites:
        score += 30 if refusalish else 0
    return score, answer


def main():
    log(f"loop start: {len(REPOS)} repos (+{len(BACKUPS)} backups)")
    results = []

    # configure connected LLM once (in-memory backend state)
    try:
        r = req("POST", "/api/projects/demo-none/synthlm/llm/config", {})  # probe 404 path ok
    except Exception:
        pass

    queue = list(REPOS)
    done_count = 0
    idx = 0
    while queue and done_count < 17:
        idx += 1
        full_name, blurb = queue.pop(0)
        n = done_count + 1
        log(f"--- repo {n}: {full_name} ({blurb}) ---")
        if not head_exists(full_name):
            log(f"SKIP dead/unreachable: {full_name}")
            if BACKUPS:
                queue.insert(0, (BACKUPS.pop(0), "backup"))
            continue

        record = {"n": n, "repo": full_name, "blurb": blurb, "url": f"https://github.com/{full_name}"}
        pid = None
        try:
            t0 = time.time()
            proj = req("POST", "/api/projects/github", {"url": f"https://github.com/{full_name}"}, timeout=900)
            pid = proj["id"]
            record["project_id"] = pid
            record["import_seconds"] = round(time.time() - t0, 1)
            log(f"imported {pid} in {record['import_seconds']}s")

            summary = req("GET", f"/api/projects/{pid}/analysis", timeout=120)
            record["analysis"] = {
                "files": summary.get("total_files"),
                "functions": summary.get("total_functions"),
                "languages": [l.get("language") for l in (summary.get("languages") or [])],
            }
            log(f"analysis: {record['analysis']}")

            t0 = time.time()
            state = req("POST", f"/api/projects/{pid}/synthlm/index", {"rebuild": False}, timeout=600)
            record["index_seconds"] = round(time.time() - t0, 1)
            stats = state.get("stats") or {}
            commands = [c.get("cmd", "") for c in (state.get("commands", {}) or {}).get("commands", [])]
            record["synthlm_stats"] = {k: stats.get(k) for k in ("files", "symbols", "calls", "index_tokens")}
            record["runbook_commands"] = commands
            log(f"synthlm index: {record['synthlm_stats']} cmds={commands[:3]}")

            tree = req("GET", f"/api/projects/{pid}/synthlm/tree", timeout=120)
            indexed_files = [f.get("rel", "") for f in (tree.get("files") or [])]
            record["indexed_files_sample"] = indexed_files[:8]

            # configure connected LLM against this project
            req("POST", f"/api/projects/{pid}/synthlm/llm/config",
                {"kind": "ollama", "base_url": "http://127.0.0.1:11434",
                 "model": "qwen2.5-coder:3b-instruct-q4_K_M", "api_key": ""}, timeout=120)

            battery = {}

            ev = req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                            {"question": "how do I run this project locally?", "budget": 1300})
            s, ans = score_run(ev, commands, indexed_files)
            done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
            battery["run"] = {"score": s, "mode": done_ev.get("mode"), "grounded": done_ev.get("grounded"),
                              "answer_head": ans[:300]}
            log(f"run score={s} mode={done_ev.get('mode')}")

            ev = req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                            {"question": "What is the entry point of this project and what does it do? Cite the files.",
                             "budget": 1300})
            s, ans = score_model(ev, indexed_files)
            battery["entry_point"] = {"score": s, "answer_head": ans[:300]}
            log(f"entry_point score={s}")

            ev = req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                            {"question": "Which files contain the core logic of this project? Explain what each does, with citations.",
                             "budget": 1300})
            s, ans = score_model(ev, indexed_files)
            battery["core_logic"] = {"score": s, "answer_head": ans[:300]}
            log(f"core_logic score={s}")

            ev = req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                            {"question": "What breaks if I change the main entry point file?", "budget": 1300})
            done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
            ans = done_ev.get("answer", "") or ""
            s = (40 if done_ev.get("mode") == "deterministic" else 0) \
                + (30 if any(f in ans for f in indexed_files) else 0) \
                + (30 if done_ev.get("grounded") or done_ev.get("mode") == "deterministic" else 0)
            battery["impact"] = {"score": s, "mode": done_ev.get("mode"), "answer_head": ans[:300]}
            log(f"impact score={s} mode={done_ev.get('mode')}")

            ev = req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                            {"question": "What database does this project use to store seismic rendering tiles?",
                             "budget": 1300})
            s, ans = score_refusal(ev)
            battery["refusal"] = {"score": s, "answer_head": ans[:300]}
            log(f"refusal score={s}")

            ev = req_ndjson(f"/api/projects/{pid}/synthlm/drive",
                            {"question": "how do I run this project locally?", "budget": 1500})
            done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
            ans = done_ev.get("answer", "") or ""
            slm_calls = done_ev.get("slm_calls", 0) or 0
            s = (40 if slm_calls >= 1 else 0) + (30 if cmd_in(ans, commands) else 0) \
                + (20 if any(e.get("type") == "ask" for e in ev) else 0) \
                + (10 if done_ev.get("grounded") else 0)
            battery["connected_run"] = {"score": s, "slm_calls": slm_calls,
                                        "grounded": done_ev.get("grounded"), "answer_head": ans[:300]}
            log(f"connected_run score={s} slm_calls={slm_calls}")

            scores = [b["score"] for b in battery.values()]
            record["battery"] = battery
            record["repo_score"] = round(sum(scores) / len(scores), 1) if scores else 0
            log(f"repo {n} SCORE={record['repo_score']}")
        except Exception as exc:  # keep the loop going; record the failure honestly
            record["error"] = f"{type(exc).__name__}: {exc}"
            record["repo_score"] = 0
            log(f"ERROR repo {n}: {record['error']}")
        finally:
            out_path = OUT / f"repo-{record.get('n', done_count + 1):02d}.json"
            out_path.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
            results.append(record)
            if pid:
                delete_workspace(pid)
                log(f"deleted workspace for {pid}")
            done_count += 1

    (OUT / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    log("loop complete")
    for r in results:
        print(f"{r.get('n')}. {r['repo']} score={r.get('repo_score')} err={r.get('error')}")


if __name__ == "__main__":
    main()
