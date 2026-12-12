# CodeAtlas Intel — Codebase Intelligence & Visualisation Platform

**Team Eternals | Unisys Problem Statement 02 | CodeRed'26**

> "See the whole codebase. Understand how everything connects."

## Architecture

- **Backend (`backend/`)**: FastAPI, NetworkX, Python AST, Tree-sitter (JS/TS/Java), Regex fallback parser, SQLite persistence, WebSockets.
- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), Dagre layout, Monaco Editor, Recharts, Framer Motion, Lucide Icons.

## Quick start — clone, setup, run (recommended)

Everything is relocatable: no absolute paths are baked in. State (SQLite DB,
extracted repos, SynthLM index) lives under `backend/data/` inside your clone
and is recreated automatically; copy `.env.example` to `.env` only if you
want to change ports/tokens/model settings (see Configuration below).

**Prerequisites:** Python 3.11+, Node 20 LTS (or 18/22), ~6 GB free disk,
internet access for the first install. Ollama + the SynthLM model are
installed by setup (you can also skip the model — deterministic features
work without it).

```powershell
# Windows (PowerShell), from the repo root
powershell -ExecutionPolicy Bypass -File .\setup.ps1
backend\.venv\Scripts\python.exe scripts\doctor.py    # verify everything
backend\.venv\Scripts\python.exe scripts\run_dev.py   # backend+frontend, Ctrl+C stops both
```

```bash
# Linux / macOS, from the repo root
./setup.sh
./backend/.venv/bin/python scripts/doctor.py
./backend/.venv/bin/python scripts/run_dev.py
```

`setup` checks Python, installs Ollama if missing, downloads the SynthLM
model (**3.3 GB**, resumable) from Hugging Face
(<https://huggingface.co/spectrX/synthlm> — public repo, **no Hugging Face
account or token needed**), creates the local `synthlm` Ollama model, and
sets up the backend virtualenv + frontend deps. Flags:
`-WithBaseModel` / `--with-base-model` (also pull the untuned base model),
`-SkipFrontend` / `--skip-frontend`, `-DryRun` / `--dry-run` (preview only).
Run setup from the repo root — the `Modelfile` references `./models/`
relative to it.

`scripts/doctor.py` re-checks every prerequisite (runtimes, venv, frontend
deps, free disk, ports 8001/5173, Ollama + model presence, partial model
downloads) and prints the exact fix for anything missing.

`scripts/run_dev.py` loads `.env`, starts backend (`127.0.0.1:8001`) and
frontend (`127.0.0.1:5173`), waits for the backend health check, opens
<http://localhost:5173/codered/>, and stops both on Ctrl+C.
Options: `--port`, `--frontend-port`, `--no-browser`. (Keep the backend on
8001 for local dev: the Vite proxy in `frontend/vite.config.ts` targets it.)

Ollama must be running for model answers; deterministic features (runbook,
structure, impact, citations) work without it.

### Configuration (`.env`)

Copy `.env.example` to `.env` at the repo root. `run_dev.py` loads it for
both processes; for manual runs export the variables in your shell or use
`run_dev.py`. All defaults work with no `.env` at all for local use:

| Variable | Default | Purpose |
|---|---|---|
| `CODERED_DATA_DIR` | `backend/data/` | DB, extracted repos, SynthLM index |
| `CODERED_API_TOKEN` | *(empty = off)* | Require Bearer token on `/api/*` |
| `CODERED_CORS_ORIGINS` | local Vite origins | Browser origins allowed by CORS |
| `CODERED_ALLOW_PRIVATE_LLM_URLS` | *(off)* | Allow private LLM provider URLs (trusted hosts only) |
| `SYNTHLM_OLLAMA_URL` | `http://127.0.0.1:11434` | Ollama server (`host.docker.internal` inside Docker) |
| `SYNTHLM_MODEL` | `synthlm` | Ollama model name |
| `SYNTHLM_INDEX_DIR` | `<data>/synthlm-index` | SynthLM index cache |
| `VITE_API_BASE_URL` | *(empty = proxy)* | Deployed frontend only: backend origin |
| `VITE_API_TOKEN` | *(empty)* | Must match `CODERED_API_TOKEN` when set |

### Troubleshooting

| Symptom | Fix |
|---|---|
| PowerShell blocks `setup.ps1` | Use the `-ExecutionPolicy Bypass` form above (one-time, this invocation only). |
| `python3-venv` missing (Debian/Ubuntu `setup.sh`) | `sudo apt install python3-venv python3-pip`, then re-run setup. |
| Port 8001/5173 already in use | `scripts/doctor.py` reports it; stop the other process. |
| Model download interrupted | Re-run setup — it resumes and verifies the exact byte size. |
| "Ollama not reachable" in doctor | Start Ollama (Start menu / `ollama serve`). Everything except model answers still works. |
| Frontend loads but API calls fail | Backend must be on port 8001 for the Vite proxy; run `scripts/run_dev.py` instead of starting pieces separately. |
| `401` from every API call | You set `CODERED_API_TOKEN`; set the matching `VITE_API_TOKEN` too, or unset the backend token for local use. |
| Chrome shows page zoomed / odd size | Per-site browser zoom — press Ctrl+0 to reset. |

## Running Locally (manual)

### Configure the API

The frontend uses the Vite `/api` and `/ws` proxies for local development. Leave
`VITE_API_BASE_URL` unset or empty; the proxies forward requests to
`http://127.0.0.1:8001`.

For a deployed frontend, configure `VITE_API_BASE_URL` as the backend origin
(for example, `https://api.example.com`, with no path or trailing slash). The
GitHub Pages workflow reads this value from the repository Actions variable
named `VITE_API_BASE_URL`. You can also set it in a frontend `.env.local` file
for a local build; do not commit `.env.local` or credentials.

### 1. Start the Backend (Port 8001)
```powershell
cd backend
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8001
```

### 2. Start the Frontend (Port 5173)
```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173` in your browser.

To configure a deployed backend for a local frontend build, copy
`frontend/.env.example` to `frontend/.env.local` and set `VITE_API_BASE_URL`.
Restart Vite after changing environment variables.

## Live Frontend

The frontend is published at [https://nipunkrishna48.github.io/codered/](https://nipunkrishna48.github.io/codered/).
Analysis features require the FastAPI backend to be hosted separately.
GitHub Actions rebuilds and deploys the frontend whenever changes are pushed to `main`.
