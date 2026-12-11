# codered (CodeAtlas Intel) — Agent Notes

FastAPI backend statically analyses a repo (uploaded ZIP, GitHub URL, or built-in
demo) into dependency/call graphs; React frontend displays them. No router:
`frontend/src/App.tsx` switches landing/upload/dashboard by state.

## Run locally

Backend must run from `backend/` (imports are absolute `app.*`):

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend && npm ci && npm run dev   # http://localhost:5173 (redirects to /codered/)
```

README's `.\.venv\Scripts\uvicorn` path is Windows-only — use the POSIX form above.

## Verify

- Frontend (also the typecheck; no lint/test script exists): `cd frontend && npm run build` (`tsc -b && vite build`)
- Backend (only test): `cd backend && .venv/bin/python tests_smoke.py` — a script via ASGI transport, **not pytest** (`pytest` collects 0 tests and misleadingly "passes"). Covers health/demo/graph/impact/chat/ZIP upload; appends demo+zip projects to the local DB on every run.
- No Python lint/format/typecheck config exists.

## Gotchas

- **Frontend does not talk to a local backend by default.** `API_BASE` in
  `frontend/src/api/client.ts` is hardcoded to the deployed Render backend
  (`https://codered-backend-w22s.onrender.com`); there is no env override. The
  `/api` + `/ws` proxy in `vite.config.ts` is dead code until you change
  `API_BASE` (e.g. `""` to use the proxy, or `http://127.0.0.1:8000`).
- **`base: "/codered/"` in `vite.config.ts` is load-bearing** for GitHub Pages
  subpath deploys. Don't "fix" it to `/`.
- **Analysis is synchronous.** `POST /api/projects/{demo,upload,github}` await
  the whole pipeline before responding. The backend broadcasts progress over
  `/ws/projects/{id}` (`backend/app/ws.py`), but the frontend never opens a
  WebSocket — there is no live progress UI.
- **API contract is duplicated by hand** — `backend/app/models/schemas.py`
  (Pydantic) ↔ `frontend/src/types/api.ts` + paths in `client.ts`. Nothing
  generates one from the other; change both together.
- **Parser wiring:** Python uses stdlib `ast` (regex fallback on `SyntaxError`);
  Tree-sitter covers only JS/TS/Java *if those packages import* — failures
  silently degrade to the regex parser (check `parse_method` on `ParsedFile`).
  Other languages are regex/metadata only. `tree-sitter-python` is not wired
  into `parser.py`.
- **LLM tutor is optional.** With no keys, `/chat` uses a deterministic local
  fallback (`mode="local_fallback"`). `LLM_API_KEY` (else `OPENAI_API_KEY`)
  calls an OpenAI-compatible endpoint (`LLM_BASE_URL`, `LLM_MODEL`);
  `GEMINI_API_KEY` is tried only when no LLM key is set, and any LLM failure
  silently falls back to local. Keys are read at import in `backend/app/config.py`
  — restart to change. There is no `.env` autoloading; export vars in the shell.
- **State is local files**, created on import/startup: SQLite DB at
  `backend/data/codebase_intel.db`, extracted repos under `backend/data/repos/`
  (gitignored). Deleting the DB orphans repo dirs. Each demo POST re-materialises
  the embedded FinPulse demo (`services/demo_repo.py`) under a fresh id.
- **Upload/extraction limits** live in `backend/app/config.py` (50 MB ZIP,
  120 MB extracted, 2500 files, 512 KB/file read) plus excluded-dir/extension
  lists shared by `extractor.py` and `analyzer.py`. Preserve the traversal
  checks in `safe_extract_zip_bytes` when touching extraction.
- **`frontend/dist/` is tracked in git** but CI rebuilds it — never hand-edit.
  `npm run build` dirties the committed hashed artifacts; restore
  (`git checkout -- frontend/dist`) unless committing them deliberately.
- **Deploy:** push to `main` triggers `.github/workflows/deploy-pages.yml`
  (Node 20, `npm ci`, build, GitHub Pages) — keep `main` buildable. The Render
  backend's hosting config (Dockerfile/`render.yaml`) is **not in this repo**;
  it can't be reproduced or changed from here.

## Wiring

- `backend/app/main.py` routes → `_run_analysis_pipeline` →
  `services/analyzer.analyze_repository` (per-file `services/parser.parse_source_file`,
  NetworkX graph/metrics) → one JSON blob per section in SQLite (`database.py`).
  GET endpoints slice that blob and return 409 until analysis is `completed`
  (file-content reads the repo from disk but still requires a ready blob).
- `services/extractor.py` = ZIP/GitHub download + safe extraction;
  `services/tutor.py` = chat retrieval/LLM; `services/demo_repo.py` = demo files.
- Frontend: `src/api/client.ts` is the only fetch layer; views live in
  `src/components/` (`DashboardShell` hosts graph/explorer/impact/tutor views).
- Check `git status` before trusting the tree: it may carry uncommitted local
  experiments (e.g. `requirements.txt` edits, scratch files) that are not part
  of the shipped app.
