# CodeAtlas Intel — Codebase Intelligence & Visualisation Platform

**Team Eternals | Unisys Problem Statement 02 | CodeRed'26**

> "See the whole codebase. Understand how everything connects."

## Architecture

- **Backend (`backend/`)**: FastAPI, NetworkX, Python AST, Tree-sitter (JS/TS/Java), Regex fallback parser, SQLite persistence, WebSockets.
- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), Dagre layout, Monaco Editor, Recharts, Framer Motion, Lucide Icons.

## Running Locally

### Configure the API

The frontend uses the Vite `/api` and `/ws` proxies for local development. Leave
`VITE_API_BASE_URL` unset or empty; the proxies forward requests to
`http://127.0.0.1:8000`.

For a deployed frontend, configure `VITE_API_BASE_URL` as the backend origin
(for example, `https://api.example.com`, with no path or trailing slash). The
GitHub Pages workflow reads this value from the repository Actions variable
named `VITE_API_BASE_URL`. You can also set it in a frontend `.env.local` file
for a local build; do not commit `.env.local` or credentials.

### 1. Start the Backend (Port 8000)
```powershell
cd backend
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000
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
