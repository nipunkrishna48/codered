# Deployment plan — Vercel (frontend + API) + Hugging Face (model), strict free tier

Date: 2026-12-13. Status: **MVP implemented and locally simulated; awaiting
account actions** (Vercel login + HF Space creation — see "Go live" below).
Implemented: `vercel.json` (Vite root build via `VITE_BASE=/`, `/api/*`
rewrite to the Python function, 300 s max duration), `api/index.py`
serverless entrypoint (state under `/tmp/codered-data`), root
`requirements.txt` (kept in sync with `backend/`), `.vercelignore`,
`SYNTHLM_TRANSPORT=hf-space` Gradio-queue transport in `synthlm/llm.py`,
and the deployable Space in `hf-space/` (ZeroGPU Gradio + llama-cpp-python
loading `spectrX/synthlm`). Verified: serverless-entrypoint simulation
(health/demo/graph/SynthLM index+deterministic chat), HF transport tests
(mocked queue), root-base frontend build. Not yet verified on a real
Vercel/HF deployment (no account tokens in the dev environment).

## Go live (account actions only, ~10 minutes)

1. **HF Space (model):** follow `hf-space/README.md` — create a Gradio
   Space on ZeroGPU hardware, upload `hf-space/*`, wake it once.
2. **Vercel project:** `vercel login`, then from the repo root
   `vercel link` + `vercel deploy --prod` (or import the repo in the
   dashboard; `vercel.json` carries the build config).
3. **Vercel env vars:** `SYNTHLM_TRANSPORT=hf-space`,
   `SYNTHLM_HF_SPACE_URL=https://<user>-synthlm.hf.space`,
   `CODERED_CORS_ORIGINS=https://<project>.vercel.app` (add your custom
   domain if any), optionally `CODERED_API_TOKEN` (then also set
   `VITE_API_TOKEN` to the same value — note the token ships in the JS
   bundle, so this only stops casual API abuse), optionally `HF_TOKEN`
   if the Space is ever made private.
4. **MVP storage caveat:** state lives in `/tmp` on the function instance.
   Warm instances reuse it, so a demo session works end-to-end, but a cold
   start/scale-out can lose projects. Persistent storage (Turso/Blob) is
   the documented next step below — not needed to demo.
Sources checked live: Vercel official docs via Context7 (`/websites/vercel`),
HF pricing + Spaces overview docs, HF Hub API for `spectrX/synthlm`,
Tavily research (Dec 2026). Web search tool was unavailable (402); docs fetched directly.

## The honest verdict first

- **Frontend on Vercel free: fully feasible.** Static SPA, generous bandwidth.
- **Backend on Vercel free (Python Fluid Functions): feasible with adaptations.**
  Hobby Fluid = 300s max duration, 2GB RAM / 1 vCPU, 500MB Python bundle.
  Our backend fits the bundle (FastAPI + tree-sitter wheels, no torch/numpy-class
  deps), and observed import/analysis times (1–36s in the 17-repo loop) fit 300s.
  The adaptations needed are storage (below), not compute.
- **Model inference on Hugging Face for $0: only demo-grade.** This is the
  constraint that decides the architecture:
  - HF Inference Providers/router: **free accounts now receive zero monthly
    credits** (changed Nov 2026) — prepaid credits or PRO ($2/mo included) required.
    Also, providers serve *their* catalog models; a private GGUF fine-tune like
    yours is not routable there anyway.
  - HF Spaces: creating Gradio/Docker Spaces officially requires a paid plan
    (PRO $9/mo), **except** free personal accounts in good standing may host
    up to **2 Gradio Spaces on ZeroGPU**. ZeroGPU free quota is small
    (community-reported ~5 GPU-min/day) with queueing + cold starts.
  - Your model file on HF (`spectrX/synthlm`, GGUF qwen2, 3.3GB, tag
    `endpoints_compatible`) is downloadable free forever — but HF does not
    *run* it for free at production quality. Inference Endpoints (paid,
    CPU from $0.03/hr) is the production path if you ever relax $0.

## Recommended architecture (strict $0)

```
Browser
  │
  ├─ Static SPA (Vite build) ──────────────► Vercel (Hobby, Fluid)
  │     base path '/' (drop /codered/ on Vercel)
  │
  ├─ POST /api/projects/upload ──direct PUT──► Vercel Blob (zip, bypasses
  │     the 4.5MB function body limit; our endpoint accepts 50MB today)
  │
  └─ REST + NDJSON ──► Vercel Python Function (FastAPI app, maxDuration 300)
                         │
                         ├─ state DB ──────► Turso (libSQL, free tier)
                         ├─ repo files ────► Vercel Blob (extracted trees)
                         └─ model calls ───► HF Space (Gradio, ZeroGPU)
                                               llama-cpp-python loads
                                               spectrX/synthlm GGUF
  Deterministic SynthLM routes (runbook/structure/impact/file) never call
  the model — they keep working at $0 even when HF quota is exhausted.
```

## Component mapping (current → deployed)

| Current | Deployed | Change size |
|---|---|---|
| `frontend/` Vite SPA, `base: "/codered/"` | Vercel static, `base: "/"` via env (`VITE_BASE`) | Small: conditional base in `vite.config.ts` |
| `backend/app/main.py` uvicorn server | Same FastAPI app exposed as one Vercel Python function (`api/index.py` wrapper + `vercel.json` rewrites) | Small: entrypoint shim, `maxDuration: 300` |
| SQLite at `CODERED_DATA_DIR/codebase_intel.db` | Turso (libSQL over HTTP) | Medium: `database.py` driver swap behind existing interface |
| Extracted repos on local disk `data/repos/` | Vercel Blob (per-project prefix); analysis reads via Blob API into `/tmp` per invocation | Medium: storage abstraction in extractor/workspace |
| SynthLM index cache `data/synthlm-index/` | Blob-cached per project (rebuild is ~0.1–2s, so cache-or-rebuild both fine) | Small: `SYNTHLM_INDEX_DIR` already env-configurable |
| Ollama at `SYNTHLM_OLLAMA_URL` (localhost) | HF Space Gradio queue API (`POST /gradio_api/queue/join` + SSE), `HF_TOKEN` server-side only | Medium: second transport in `synthlm/llm.py` alongside Ollama |
| ZIP upload via function body (50MB) | Client direct-to-Blob upload, function receives blob URL | Medium: upload flow rework on both sides |
| GitHub import (function downloads zipball) | Unchanged, within 300s for repos ≤ ~50MB extracted | None |
| WebSocket `/ws/projects/{id}` | Dropped/not ported (frontend never consumed it) | None — documented skip |
| `frontend/public/scene/*` (11.8MB) | Vercel static assets (bandwidth counts) | None |

Bundle hygiene: Vercel Python has **no tree-shaking** — everything reachable
ships. Use `.vercelignore` to exclude `tests/`, `docs/repo-eval/`, dev assets;
keep `requirements.txt` runtime-only (already true) and ship
`app/analysis/queries/*.scm` (already required at runtime).

## Request flows after migration

1. **Import ZIP:** browser uploads zip straight to Blob (signed token from a
   tiny function call) → `POST /import/complete {blobUrl}` → function extracts
   to `/tmp`, analyzes (≤300s), writes artifacts to Turso + extracted tree to
   Blob, returns project. Polling not needed at current repo sizes.
2. **Import GitHub:** unchanged server-side download → same analysis path.
3. **Chat (Direct):** function runs deterministic routes locally ($0, instant);
   model routes call the HF Space queue and relay-token-stream as NDJSON.
   Cold Space wake (30–120s) eats into the 300s budget — first-token latency
   warning in UI when Space is waking. Deterministic fallback keeps the app
   useful throughout.
4. **Connected (Drive):** multiple Space calls per prompt; each is a separate
   queue job. Cap rounds lower on Vercel (time budget check between calls:
   stop and synthesize from collected findings before ~240s — the existing
   fallback already does this shape).
5. **Source Explorer:** reads file content from Blob via the function
   (or signed Blob URLs directly — prefer function to keep path safety).

## Free-tier budget (the numbers that bound us)

| Resource | Free limit (verified) | Our usage |
|---|---|---|
| Vercel function duration | 300s max (Hobby + Fluid) | Analysis 1–36s observed; chat/drive bounded by design |
| Vercel Python bundle | 500MB uncompressed | FastAPI+tree-sitter ≈ well under; verify at first deploy |
| Vercel function memory | 2GB / 1vCPU (Hobby max) | Analysis of large repos is the tightest fit — repo size guardrails in place already (120MB extracted cap) |
| Vercel Blob | 1GB storage included | Extracted trees: cap per project, delete-on-reimport |
| Turso | 500MB DB, generous reads (verify current plan at signup) | Artifacts JSON blobs are the bulk — monitor |
| HF ZeroGPU (free account) | 2 Gradio Spaces, small daily GPU quota, queueing | Demo-grade chat; deterministic mode unaffected |
| HF model download | Free/unlimited | Space pulls GGUF at build/run |

## Phased rollout (each phase independently shippable)

0. **Repo hygiene (no behaviour change):** conditional Vite base, `vercel.json`
   draft, `.vercelignore`, config audit (all secrets env-only). Local dev unchanged.
1. **Frontend → Vercel static** (API base env points at current backend).
   Landing + dashboard render online immediately; backend still local/Render.
2. **Backend → Vercel Functions** with Turso + Blob storage abstraction behind
   the existing `CODERED_DATA_DIR` seam. Local dev still works via env switch.
3. **HF Space:** Gradio Space on ZeroGPU loading `spectrX/synthlm` via
   llama-cpp-python; `synthlm/llm.py` gains HF transport selected by
   `SYNTHLM_TRANSPORT=ollama|hf-space`. Ollama path remains for local dev.
4. **Hardening:** timeouts with honest error events, Blob/index caching,
   cold-start UX copy ("waking the model…"), usage alerts from provider dashboards.

## Risks & decisions needed from you

1. **Model serving quality at $0** — ZeroGPU free quota is the binding
   constraint. Options: (a) accept demo-grade chat (recommended first),
   (b) PRO $9/mo → Docker Space on CPU Basic (sleep after 48h idle, wake on
   visit) running Ollama properly, (c) Inference Endpoints CPU ~$24/mo
   always-on. Deterministic SynthLM features are unaffected by all of this.
2. **Turso vs Neon** — libSQL keeps the SQLite-shaped `database.py` largely
   intact; Postgres is cleaner long-term but a bigger rewrite. Recommend Turso.
3. **Domain/base path** — Vercel root deploy means dropping the `/codered/`
   subpath (GitHub Pages keeps it via env). Confirm you're fine with the
   Vercel URL being the canonical demo link.

## Not verified in this plan (check at implementation time)

- Exact current Turso/Blob free quotas and Vercel Hobby invocation/bandwidth
  allowances (dashboards; numbers drift).
- ZeroGPU daily quota mechanics for API (non-browser) callers.
- Whether `llama-cpp-python` loads the q8_0 GGUF acceptably on ZeroGPU
  hardware within queue time limits — Phase 3 spike will answer this in
  an afternoon; if it fails, fall back to (b)/(c) above.
