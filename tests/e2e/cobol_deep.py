"""Deep questions on the 3 COBOL repos after gap fixes. Records citations
(incl. entailment verdicts) per answer. Run: python tests/e2e/cobol_deep.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repo_loop as rl  # noqa: E402

QUESTIONS = {
    "meyfa/CobolCraft": [
        ("flow", "Walk me through what happens from packet receipt to handling, following the call chain in src/main.cob and the packet handlers. Cite files and lines.", "model"),
        ("reverse_impact", "Who calls SendPacket-AckBlockChange and where exactly?", "model"),
        ("trap_cics", "What CICS transactions does this project define and how are they invoked?", "model"),
    ],
    "jmsdnns/webbol": [
        ("flow", "Walk through a full request lifecycle in webbol: from WEBSERVER.ACcept-Loop accepting a socket connection to the HTTP response being sent. Name each paragraph involved with citations.", "model"),
        ("detail_url_decode", "How exactly does URL-DECODE handle percent escapes like %20? Quote the relevant lines.", "model"),
        ("connected_flow", "Explain how a request flows through webbol from socket accept to response, asking synthLM as needed.", "drive"),
    ],
    "azac/cobol-on-wheelchair": [
        ("flow", "How does cow.cbl route an incoming web request? Walk paragraph by paragraph with citations.", "model"),
        ("trap_personas", "Where in this codebase are the personas and reactions database tables created?", "model"),
        ("trap_sql", "Show me the EXEC SQL statements this project uses for database access.", "model"),
    ],
}

OUT = rl.OUT / "cobol-deep.json"


def main():
    results = []
    for full_name, questions in QUESTIONS.items():
        rec = {"repo": full_name, "answers": {}}
        pid = None
        try:
            proj = rl.req("POST", "/api/projects/github", {"url": f"https://github.com/{full_name}"}, timeout=900)
            pid = proj["id"]
            rec["project_id"] = pid
            state = rl.req("POST", f"/api/projects/{pid}/synthlm/index", {"rebuild": False}, timeout=600)
            tree = rl.req("GET", f"/api/projects/{pid}/synthlm/tree", timeout=120)
            indexed_files = [f.get("rel", "") for f in (tree.get("files") or [])]
            rl.req("POST", f"/api/projects/{pid}/synthlm/llm/config",
                   {"kind": "ollama", "base_url": "http://127.0.0.1:11434",
                    "model": "qwen2.5-coder:3b-instruct-q4_K_M", "api_key": ""}, timeout=120)
            for qid, question, kind in questions:
                if kind == "drive":
                    ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/drive", {"question": question, "budget": 1500})
                else:
                    ev = rl.req_ndjson(f"/api/projects/{pid}/synthlm/chat", {"question": question, "budget": 1500})
                done = next((e for e in reversed(ev) if e.get("type") == "done"), {})
                rec["answers"][qid] = {
                    "question": question,
                    "mode": done.get("mode"),
                    "grounded": done.get("grounded"),
                    "citations": done.get("citations") or [],
                    "slm_calls": done.get("slm_calls"),
                    "answer": (done.get("answer") or "")[:900],
                }
                cites = rec["answers"][qid]["citations"]
                rl.log(f"{full_name} {qid}: grounded={done.get('grounded')} "
                       f"cites={[(c.get('path'), c.get('ok'), c.get('reason')) for c in cites][:4]}")
        except Exception as exc:
            rec["error"] = f"{type(exc).__name__}: {exc}"
            rl.log(f"ERROR {full_name}: {rec['error']}")
        results.append(rec)
        OUT.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    for r in results:
        print(r["repo"], "done" if "error" not in r else r["error"])


if __name__ == "__main__":
    main()
