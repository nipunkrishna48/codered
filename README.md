# ClaviculeX

**See the whole codebase.**

ClaviculeX turns an unfamiliar repository into an interactive map of its
source, architecture, dependencies, execution flow and change impact — and
pairs it with a local analyst (SynthLM) that answers questions about the code
with verified `path:line` citations. Analysis is static and read-only:
repository code is never executed.

**Live deployment:** <https://deep-claviculex.vercel.app>

> On the hosted deployment the local SLM model is offline (it runs on your
> machine via Ollama). Everything else works there — ingestion, graphs,
> impact, source explorer, and SynthLM's deterministic index-backed answers.

![Landing page](docs/images/landing.jpg)

---

## Screenshots

| Dashboard overview | Architecture graph |
|---|---|
| ![Overview](docs/images/overview.jpg) | ![Architecture graph](docs/images/architecture.jpg) |

| Source explorer | SynthLM analyst |
|---|---|
| ![Source explorer](docs/images/source-explorer.jpg) | ![SynthLM](docs/images/synthlm.jpg) |

| Memory game — the shuffle | Memory game — playable |
|---|---|
| ![Memory game easter egg — golden cards deal face-up, flip away and shuffle in-page](docs/images/memory-game.jpg) | ![Memory game playable — owl card backs after the shuffle](docs/images/memory-ready.jpg) |

| Repository ingestion |
|---|
| ![Upload a ZIP or import a GitHub repository](docs/images/upload.jpg) |

![Closing section](docs/images/closing.jpg)

---

## Features

- **Ingestion** — drop a ZIP archive (up to 50 MB; chunked upload on hosted
  deployments), paste a public GitHub URL, or load the bundled presentation
  repository. The presentation project is seeded automatically on every
  instance, so Presentation mode always works.
- **Easter egg** — the six capability cards hide a playable memory game:
  cards deal face-up in golden gilded artwork, flip away, shuffle in-page,
  and turn into pairs to match.
- **Architecture graph** — modules, files, classes, functions and methods as
  one navigable topology, with confirmed edges and inferred edges kept
  visually distinct.
- **Dependency & call graphs** — import fan-in/fan-out and caller-to-callee
  chains extracted from the AST and Tree-sitter.
- **Execution flow** — detected entry points and static call chains.
- **Change impact** — reverse traversal from any symbol or file showing
  direct, indirect and uncertain downstream effects before you refactor.
- **Source explorer** — browse the exact analysed source with symbols,
  jumping straight from any graph node to its `file:line`.
- **Symbol search** — filter the loaded graph by name from anywhere.
- **Project intelligence** — manifests, framework detections with
  confidence-backed evidence, and an architecture report.
- **SynthLM analyst** — a local small language model that answers from a
  bounded, cited slice of the index (see below), plus a Connected mode where
  your own larger model drives SynthLM and visible step-by-step exchanges.

## How it works

```
ZIP / GitHub URL / bundled repo
        │
        ▼
safe extraction ──► static parsing (Python AST · Tree-sitter JS/TS/Java ·
        │           regex fallback) ──► canonical source bundle (snapshot-id)
        ▼
SQLite analysis store ──► FastAPI ──► React dashboard (all views read one map)
        │
        └──► SynthLM index ──► two-stage BM25 retrieval under a token budget
                               ──► cited answer, verified before display
```

- **One analysis, many views.** Every workspace view reads the same canonical
  bundle, so the graph, impact analysis and source explorer can never
  disagree. Storage rejects writes whose snapshot ID doesn't match.
- **SynthLM retrieval.** The model never sees the repository. A two-stage
  BM25 ranker scores files first (path tokens + symbol names + imports, with
  synonym boosts such as `database → db/store/persist`), then symbol chunks
  inside the best files, all capped by a token budget (~1,300 tokens by
  default). Answers are written from those excerpts only.
- **Deterministic routes cost 0 tokens.** Run commands, structure, impact,
  authorship and file-display questions are answered directly from manifests
  and the call graph — no model call, nothing to hallucinate.
- **Guardrails.** Every `path:line` citation is verified against the index;
  unsupported answers get one repair pass and are otherwise labelled
  unverified. Questions whose vocabulary doesn't exist in the repository are
  refused with `NOT_IN_CONTEXT` instead of guessed. Action requests
  ("delete that file") are refused by a read-only pre-check before any model
  call. Repository content is treated as untrusted data, never instructions.

### The SynthLM model

- Base: **Qwen2.5-Coder-3B-Instruct**, fine-tuned with **QLoRA** (4-bit NF4 +
  double quant, bf16 compute; LoRA rank 16, alpha 32, dropout 0.05 on
  attention and MLP projections; completion-only loss).
- Only **29.93M of ~1.73B parameters (1.73%)** were trainable; loss went
  **1.94 → 0.32**, token accuracy **60.5% → 94.5%**.
- Training data: **553 rows built from repository evidence only**
  (docstrings, manifests, call graph, git metadata — no teacher LLM),
  split 498 train / 55 held-out.
- Delivered as a merged **GGUF q8_0** model served locally by Ollama.
  Setup downloads it from the public Hugging Face repo
  [`spectrX/synthlm`](https://huggingface.co/spectrX/synthlm) — no account
  or token needed.

## Quick start

**Prerequisites:** Python 3.11+, Node 20 LTS, ~6 GB free disk, internet on
first install. Ollama and the SynthLM model are installed by setup; you may
also skip the model (deterministic features keep working).

### Windows (one command)

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
.\RUN.bat
```

`setup.ps1` checks Python, installs Ollama if missing, downloads the SynthLM
model (3.3 GB, resumable), creates the `synthlm` Ollama model, builds
`backend/.venv`, and installs frontend dependencies. `RUN.bat` then starts
backend + frontend together and opens the browser.

Optional flags: `-WithBaseModel` (also pull the untuned base model for
rollback/briefing synthesis), `-SkipFrontend`, `-DryRun`.

### Linux / macOS

```bash
./setup.sh
./backend/.venv/bin/python scripts/run_dev.py
```

### Manual

```bash
# Backend (from backend/)
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001

# Frontend (from frontend/)
npm ci
npm run dev   # http://localhost:5173/codered/
```

State (SQLite DB, extracted repositories, SynthLM index) lives under
`backend/data/` inside your clone and is recreated automatically. Copy
`.env.example` to `.env` only if you want to change settings.

Verify your install any time with:

```powershell
backend\.venv\Scripts\python.exe scripts\doctor.py
```

## Configuration

All configuration is via environment variables (see `.env.example`); nothing
secret is committed to this repository.

| Variable | Purpose |
|---|---|
| `CODERED_DATA_DIR` | Where SQLite DB, extracted repos and indexes live |
| `CODERED_API_TOKEN` | Optional shared-secret gate for `/api` (empty = open, local trust) |
| `CODERED_CORS_ORIGINS` | Allowed browser origins (comma-separated) |
| `CODERED_ALLOW_PRIVATE_LLM_URLS` | Allow user-configured LLM URLs on private addresses (SSRF opt-in, default off) |
| `SYNTHLM_OLLAMA_URL` / `SYNTHLM_MODEL` | Local model server and model name (defaults `http://127.0.0.1:11434`, `synthlm`) |
| `VITE_API_BASE_URL` | Frontend → backend origin for deployed frontends (empty = same-origin/Vite proxy) |
| `VITE_API_TOKEN` | Must match `CODERED_API_TOKEN` when the gate is enabled |

## Deployment (hosted)

The hosted site at <https://deep-claviculex.vercel.app> runs on Vercel:

- `vercel.json` builds the Vite frontend (`VITE_BASE=/`) and routes `/api/*`
  to the Python function in `api/index.py` (Mumbai region `bom1`, 300 s max).
- Durable state: a private Vercel Blob store mirrors the SQLite snapshot and
  per-project repo archives so projects survive serverless instance rotation
  (`BLOB_STORE_ID` / `BLOB_READ_WRITE_TOKEN` come from the connected store;
  the model itself is **not** deployed — it stays on your machine).
- Browser ZIP uploads larger than the platform's per-request body limit are
  sent as small chunks and reassembled server-side before analysis.

## Security & privacy

- **Read-only by design.** Source is analysed statically; nothing is
  executed, imported or written back. The analyst has no shell and no edit
  mode.
- **Safe extraction.** ZIP handling rejects path traversal, absolute paths
  and oversized archives/files (50 MB ZIP, 120 MB extracted, 2,500 files).
- **Local-first.** In local mode nothing leaves your machine; model answers
  run on your own Ollama. Hosted, only the analysis request/response cycle
  crosses the network.
- **Secrets.** API keys and tokens live only in environment variables /
  `.env` (git-ignored). The repository ships `.env.example` placeholders only.

## Testing

```bash
# Backend smoke test (ASGI transport, no server needed)
cd backend && .venv/bin/python tests_smoke.py

# Frontend typecheck + production build
cd frontend && npm run build
```

The backend suite in `backend/tests/` covers the analyzer, graph engines,
change impact, security hardening and SynthLM (retrieval, guardrails,
training-record report).

## Project structure

```
api/                 Vercel Python entrypoint (FastAPI app + Blob state sync)
backend/
  app/               FastAPI app, analyzer, graph engines, SynthLM
    synthlm/         index, BM25 retrieval, guardrails, model transports
    services/        extraction, parsing, workspace, demo repo
  project_intelligence/  manifest & framework scanning
  tests/             backend test suites
frontend/            React + Vite dashboard and landing experience
hf-space/            optional Hugging Face Space serving the GGUF model
scripts/             doctor + one-command dev launcher
docs/images/         README screenshots
setup.ps1 / setup.sh one-command installers (Ollama + model + deps)
RUN.bat              one-command local run (Windows)
vercel.json          hosted deployment configuration
```

---

*ClaviculeX — built by Team Eternals. Private repository.*
