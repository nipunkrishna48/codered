# ClaviculeX

**See the whole codebase.**

ClaviculeX turns an unfamiliar repository into an interactive map of its
source, architecture, dependencies, execution flow and change impact — and
pairs it with a local analyst (SynthLM) that answers questions about the code
with verified `path:line` citations. Analysis is static and read-only:
repository code is never executed.

**Live deployment:** <https://deep-claviculex.vercel.app>

![Opening scene](docs/images/intro-laptop.jpg)

*It starts here — scroll to enter. The laptop scene zooms into the product,
and the page unfolds around the owl.*

---

## Why this exists

Every engineer has lived this moment: you inherit a repository nobody fully
understands, you need to change one thing, and the scariest question in the
room is *"what else will this break?"* Documentation is stale, the original
authors have moved on, and reading the whole tree file-by-file could take
days.

ClaviculeX is built for exactly that moment:

- **New joiners** get the whole shape of a system on day one instead of
  spending a week lost in folders.
- **Refactors** become calmer when you can see every caller of the thing
  you're about to touch before you touch it.
- **Reviewers** no longer have to imagine a change's blast radius — it's
  mapped, with the source one click away.
- **AI agents** get structured, cited repository intelligence instead of a
  raw dump of files.

![Landing hero](docs/images/landing.jpg)

*One upload, one canonical analysis — every view in the workspace reads from
the same map.*

## Start with any repository

![Ingestion](docs/images/upload.jpg)

Drop a ZIP archive (up to 50 MB), paste a public GitHub URL, or press
**Presentation mode** to load the built-in FinPulse example instantly. The
presentation project is seeded automatically on every instance, so it is
always there when you need it. On the hosted deployment, large ZIPs are
uploaded in small chunks and reassembled server-side, because hosted
functions cap individual request bodies.

Once ingested, the repository is extracted safely (path-traversal, size and
file-count limits enforced), parsed statically, and stored as one canonical
bundle. Everything after this point reads from that single bundle.

## See the shape of the system

![Architecture graph, full topology](docs/images/architecture-wide.jpg)

The architecture graph shows the whole topology at once — modules, files,
classes, functions and methods, connected by imports, contains, calls and
dependencies. Filter by node or edge type, search by name, replot in a
different layout, or zoom out to the minimap to keep your bearings in a
graph with thousands of nodes.

![Architecture graph with a selected method](docs/images/architecture.jpg)

Click any node and the graph turns into an answer: the inspector shows the
signature, the exact `file:line` span, in/out degree, and every incoming and
outgoing link. From there you can jump straight to the source, isolate the
node's neighbourhood, or run an impact check — without losing your place.

## Follow execution, predict breakage

![Call graph](docs/images/call-graph.jpg)

The call graph traces caller-to-callee chains at function level, extracted
via AST and Tree-sitter. Dashed lines mark statically inferred calls, so
proven relationships and best-effort guesses are never confused.

Change Impact takes this further: pick any symbol or file and ClaviculeX
traverses reverse dependencies to show what breaks, what is affected
indirectly, and what is merely uncertain — before you make the change.

![Overview](docs/images/overview.jpg)

The overview ties it together: totals, most-connected modules (the files
most of the system leans on), detected entry points, critical components,
language breakdown and the analysis pipeline log.

## Every claim opens the source

![Source explorer](docs/images/source-explorer.jpg)

Graphs are only useful if you can check them. The Source Explorer opens the
exact analysed source — same snapshot, same bytes — with its symbols listed
above the code. Click a node in any graph, an impact result, or a citation,
and you land on the precise lines behind the claim.

## Ask the codebase — with receipts

![SynthLM answering a run question at zero tokens](docs/images/synthlm-run.jpg)

SynthLM — a small language model fine-tuned for this job — answers questions
from a bounded index of the repository, and every factual claim carries a
verified `path:line` citation.

Notice the answer above: *"How do I run it locally?"* was answered from the
repo's own manifests at **0 tokens** — a deterministic route that never
calls the model. Run commands, structure, impact and authorship questions
work the same way: decided by data we already have, so there is nothing to
hallucinate.

![SynthLM answering an impact question](docs/images/synthlm.jpg)

Model-written answers follow the same discipline. Retrieval is two-stage
BM25 under a hard token budget (~1,300 tokens): first files are ranked by
path tokens, symbol names and imports (with synonym boosts — `database`
finds the store file even though neither word appears in it), then symbol
chunks inside those files. The model never sees the repository; it sees a
ranked map plus a few citable excerpts.

Guardrails run before and after the model:

- **Citation verification** — every `path:line` is checked against the
  index. Unsupported answers get one repair pass; if still unverified they
  are labelled as such, never silently trusted.
- **Scope refusal** — ask about a payment gateway that doesn't exist in a
  fintech repo and SynthLM answers `NOT_IN_CONTEXT` instead of inventing an
  integration.
- **Read-only pre-checks** — action requests ("delete that file") are
  refused before any model call; the analyst suggests, a human acts.
- **Deterministic truth passes through** — even in Connected mode (where
  your own larger model drives SynthLM step-by-step), runbook and impact
  answers come from manifests and the call graph.

### How SynthLM was trained

- Base model: **Qwen2.5-Coder-3B-Instruct**, fine-tuned with **QLoRA**
  (4-bit NF4 + double quant, bf16 compute; LoRA rank 16, alpha 32,
  dropout 0.05 on attention and MLP projections; completion-only loss).
- Only **29.93M of ~1.73B parameters (1.73%)** were trainable; loss went
  **1.94 → 0.32** and token accuracy **60.5% → 94.5%**.
- **553 training rows built from repository evidence only** — docstrings,
  manifests, call graphs and git metadata, split 498 train / 55 held-out.
  No teacher LLM wrote the training answers.
- Delivered as a merged **GGUF q8_0** model served locally by Ollama.
  Setup downloads it from the public Hugging Face repo
  [`spectrX/synthlm`](https://huggingface.co/spectrX/synthlm) — no account
  or token needed.

## The landing page is alive, too

![Golden transition](docs/images/golden-flash.jpg)

*Scrolling past the laptop triggers a golden ripple transition into the
landing experience.*

The six capability cards on the landing page hide an easter egg: a playable
memory game. Press **Play** and the capability cards deal out face-up in
golden gilded artwork, flip away, and shuffle in-page into owl-backed
cards ready to match.

![Memory game — the deal and shuffle](docs/images/memory-game.jpg)

![Memory game — playable backs](docs/images/memory-ready.jpg)

---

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

The backend suite in `backend/tests/` (179 test functions) covers the
analyzer, graph engines, change impact, security hardening and SynthLM
(retrieval, guardrails, training-record report).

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
