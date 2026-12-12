"""COBOL retest: full engine probes + deep-question battery on the 3 COBOL repos.

Run:  python tests/e2e/cobol_retest.py
Writes docs/repo-eval/cobol-retest.json; does NOT delete workspaces
(run verify_cobol_ui.py for screenshots first, then delete gh-* dirs).
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repo_loop as rl  # noqa: E402

REPOS = ["meyfa/CobolCraft", "jmsdnns/webbol", "azac/cobol-on-wheelchair"]
OUT = rl.OUT / "cobol-retest.json"


def main():
    results = []
    for full_name in REPOS:
        rec = {"repo": full_name, "url": f"https://github.com/{full_name}", "engines": {}, "battery": {}}
        pid = None
        try:
            proj = rl.req("POST", "/api/projects/github", {"url": f"https://github.com/{full_name}"}, timeout=900)
            pid = proj["id"]
            rec["project_id"] = pid
            rl.log(f"cobol-retest {full_name} -> {pid}")

            a = rl.req("GET", f"/api/projects/{pid}/analysis", timeout=120)
            rec["engines"]["summary"] = {
                "files": a.get("total_files"), "functions": a.get("total_functions"),
                "classes": a.get("total_classes"), "methods": a.get("total_methods"),
                "dependencies": a.get("total_dependencies"), "calls": a.get("total_calls"),
                "entry_points": len(a.get("entry_points") or []),
                "languages": [l.get("language") for l in (a.get("languages") or [])],
                "frameworks": a.get("frameworks"), "status": a.get("analysis_status"),
            }
            g = rl.req("GET", f"/api/projects/{pid}/graph", timeout=120)
            ntypes, etypes = {}, {}
            for n in g.get("nodes", []):
                ntypes[n.get("type")] = ntypes.get(n.get("type"), 0) + 1
            for e in g.get("edges", []):
                etypes[e.get("type")] = etypes.get(e.get("type"), 0) + 1
            rec["engines"]["graph"] = {"nodes": len(g.get("nodes", [])), "edges": len(g.get("edges", [])),
                                      "node_types": ntypes, "edge_types": etypes}
            cg = rl.req("GET", f"/api/projects/{pid}/call-graph", timeout=120)
            rec["engines"]["call_graph"] = {"nodes": len(cg.get("nodes", [])), "edges": len(cg.get("edges", []))}
            ef = rl.req("GET", f"/api/projects/{pid}/execution-flow", timeout=120)
            rec["engines"]["execution_flow"] = {"total_flows": ef.get("total_flows")}
            intel = rl.req("GET", f"/api/projects/{pid}/intelligence", timeout=120)
            arch = intel.get("architecture") or {}
            rec["engines"]["intelligence"] = {
                "manifests": len(intel.get("manifests") or []),
                "frameworks": intel.get("frameworks"),
                "arch_available": arch.get("dependency_data_available"),
                "arch_modules": arch.get("total_modules"),
                "arch_deps": arch.get("total_dependencies"),
                "coupled": len(arch.get("highly_coupled_modules") or []),
                "isolated": len(arch.get("isolated_modules") or []),
                "cycles": len(arch.get("circular_dependencies") or []),
                "diagnostics": len(intel.get("diagnostics") or []),
            }
            rl.log(f"engines: {json.dumps(rec['engines'])[:300]}")

            state = rl.req("POST", f"/api/projects/{pid}/synthlm/index", {"rebuild": False}, timeout=600)
            st = state.get("stats") or {}
            commands = [c.get("cmd", "") for c in (state.get("commands", {}) or {}).get("commands", [])]
            rec["synthlm"] = {"stats": {k: st.get(k) for k in ("files", "symbols", "calls", "index_tokens")},
                              "commands": [c for c in commands if c][:6]}
            tree = rl.req("GET", f"/api/projects/{pid}/synthlm/tree", timeout=120)
            indexed_files = [f.get("rel", "") for f in (tree.get("files") or [])]
            rl.req("POST", f"/api/projects/{pid}/synthlm/llm/config",
                   {"kind": "ollama", "base_url": "http://127.0.0.1:11434",
                    "model": "qwen2.5-coder:3b-instruct-q4_K_M", "api_key": ""}, timeout=120)

            battery = {}
            ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                               {"question": "how do I run this project locally?", "budget": 1300})
            s, ans = rl.score_run(ev, commands, indexed_files)
            done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
            battery["run"] = {"score": s, "mode": done_ev.get("mode"), "grounded": done_ev.get("grounded"), "answer": ans[:600]}

            ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                               {"question": "What is the entry point of this project and what does it do? Cite the files.", "budget": 1300})
            s, ans = rl.score_model(ev, indexed_files)
            battery["entry_point"] = {"score": s, "answer": ans[:600]}

            ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                               {"question": "Which files contain the core logic of this project? Explain what each does, with citations.", "budget": 1300})
            s, ans = rl.score_model(ev, indexed_files)
            battery["core_logic"] = {"score": s, "answer": ans[:600]}

            ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                               {"question": "What breaks if I change the main entry point file?", "budget": 1300})
            done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
            ans = done_ev.get("answer", "") or ""
            s = (40 if done_ev.get("mode") == "deterministic" else 0) \
                + (30 if any(f in ans for f in indexed_files) else 0) \
                + (30 if done_ev.get("grounded") or done_ev.get("mode") == "deterministic" else 0)
            battery["impact"] = {"score": s, "mode": done_ev.get("mode"), "answer": ans[:600]}

            # Paragraph-level impact using a real, called paragraph from the graph.
            called = [n for n in g.get("nodes", []) if n.get("type") == "function"
                      and (n.get("metrics") or {}).get("in_degree", 0) > 0]
            called.sort(key=lambda n: -(n.get("metrics") or {}).get("in_degree", 0))
            para = called[0]["name"] if called else None
            rec["engines"]["top_called_paragraph"] = para
            if para:
                ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                                   {"question": f"What breaks if I change the {para} paragraph?", "budget": 1300})
                done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
                ans = done_ev.get("answer", "") or ""
                s = (40 if done_ev.get("mode") == "deterministic" else 0) \
                    + (30 if para.lower() in ans.lower() and ("PERFORM" in ans.upper() or "call" in ans.lower()) else 0) \
                    + (30 if done_ev.get("grounded") or done_ev.get("mode") == "deterministic" else 0)
                battery["paragraph_impact"] = {"score": s, "paragraph": para, "mode": done_ev.get("mode"), "answer": ans[:600]}
            else:
                battery["paragraph_impact"] = {"score": 0, "paragraph": None, "answer": ""}

            ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat",
                               {"question": "What database does this project use to store seismic rendering tiles?", "budget": 1300})
            s, ans = rl.score_refusal(ev)
            battery["refusal"] = {"score": s, "answer": ans[:600]}

            ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/drive",
                               {"question": "how do I run this project locally?", "budget": 1500})
            done_ev = next((e for e in reversed(ev) if e.get("type") == "done"), {})
            ans = done_ev.get("answer", "") or ""
            slm_calls = done_ev.get("slm_calls", 0) or 0
            s = (40 if slm_calls >= 1 else 0) + (30 if rl.cmd_in(ans, commands) else 0) \
                + (20 if any(e.get("type") == "ask" for e in ev) else 0) \
                + (10 if done_ev.get("grounded") else 0)
            battery["connected_run"] = {"score": s, "slm_calls": slm_calls,
                                        "grounded": done_ev.get("grounded"), "answer": ans[:600]}

            core = [battery[k]["score"] for k in ("run", "entry_point", "core_logic", "impact", "refusal", "connected_run")]
            rec["battery"] = battery
            rec["repo_score"] = round(sum(core) / len(core), 1)
            rl.log(f"{full_name} retest SCORE={rec['repo_score']} " +
                   " ".join(f"{k}={v['score']}" for k, v in battery.items()))
        except Exception as exc:
            rec["error"] = f"{type(exc).__name__}: {exc}"
            rec["repo_score"] = 0
            rl.log(f"ERROR {full_name}: {rec['error']}")
        results.append(rec)
        OUT.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")

    print(json.dumps([(r["repo"], r.get("repo_score")) for r in results], indent=1))


if __name__ == "__main__":
    main()
