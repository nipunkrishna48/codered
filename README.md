# CodeAtlas Intel — Codebase Intelligence & Visualisation Platform

**Team Eternals | Unisys Problem Statement 02 | CodeRed'26**

> "See the whole codebase. Understand how everything connects."

## Architecture

- **Backend (`backend/`)**: FastAPI, NetworkX, Python AST, Tree-sitter (JS/TS/Java), Regex fallback parser, SQLite persistence, WebSockets.
- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), Dagre layout, Monaco Editor, Recharts, Framer Motion, Lucide Icons.

## Quick start — one-command local setup (recommended)

Clone the repo, then run the installer for your OS. It checks Python 3.11+,
installs Ollama if missing, downloads the SynthLM model (**3.3 GB**) from
Hugging Face (<https://huggingface.co/spectrX/synthlm> — public repo, **no
Hugging Face account or token needed**), creates the local `synthlm` Ollama
model, and sets up the backend virtualenv (plus frontend deps unless skipped):

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

```bash
# Linux / macOS
./setup.sh
```

Useful flags: `-WithBaseModel` / `--with-base-model` (also pull the untuned
`synthlm-base`), `-SkipFrontend` / `--skip-frontend`, `-DryRun` / `--dry-run`
(print actions without executing).

Then run the app (two terminals):

```powershell
cd backend
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8001
```
```bash
cd frontend && npm run dev   # http://localhost:5173/codered/
```

Ollama must be running for model answers; deterministic features (runbook,
structure, impact, citations) work without it.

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
