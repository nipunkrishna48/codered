# Audit remediation — friend's-Claude report (main2) responses

Date: 2026-12-13. Branch: `main2`. Each AUD item from
`CodeRed_Repository_Audit_Report.docx` is addressed below. Several audit
failures were environment artifacts (dependencies not installed in the
inspecting environment); those are noted, not "fixed" in code.

## Fixed in code

- **AUD-001 (CRITICAL) Windows scanner rejected.** `scanner.py` now has a
  Path-based Windows traversal behind the same interface as the POSIX
  fd/O_NOFOLLOW path: every entry is `lstat`-checked, symlinks/junctions and
  other reparse points are skipped (never descended), hard-linked files,
  cross-device ("mount") entries and secret-like names keep their existing
  policy, and files are re-stat'ed after open to detect changes mid-read.
  Verified on Windows (real temp workspace: `main.py` + `pkg/mod.py` found,
  `.env` excluded, `.gitignore` honoured) and by the full Linux suite.
- **AUD-002 (CRITICAL) no access control.** Opt-in shared-secret gate:
  set `CODERED_API_TOKEN` and every `/api/*` route except `/api/health`
  requires `Authorization: Bearer <token>` (or `X-API-Key`), compared in
  constant time. Unset = disabled, preserving trusted local use. Frontend
  sends it when `VITE_API_TOKEN` is set. This is a single demo secret, not
  per-user accounts (see Residuals).
- **AUD-003 (HIGH) SSRF via provider URLs.** `validate_llm_url` gates every
  user-supplied LLM endpoint (config + discover): https required for
  non-loopback, embedded URL credentials rejected, and hosts resolving to
  private/loopback/link-local/reserved addresses are blocked (covers cloud
  metadata `169.254.169.254`). Loopback is allowed only for Ollama, or
  anywhere with the explicit server-side opt-in
  `CODERED_ALLOW_PRIVATE_LLM_URLS=1`.
- **AUD-006 CORS wildcard + credentials.** Replaced with an explicit
  allowlist (`CODERED_CORS_ORIGINS`, default localhost:5173), restricted
  methods/headers, and credentials are never combined with `*`.
- **AUD-004 Pages workflow branch.** `deploy-pages.yml` now triggers on
  `main` and `main2`.
- **AUD-005 port mismatch.** Standardised on **8001** (vite proxy, README,
  AGENTS.md, setup scripts).
- **AUD-007/008 dead WebSocket progress.** The unused `projectSocket.ts`
  client was removed. Upload copy now states honestly that extraction +
  analysis run inside the single request after upload completes. (Backend
  still broadcasts progress/events for any future client.)
- **AUD-009 pytest collecting `data/repos`.** `backend/pytest.ini` sets
  `testpaths = tests` and excludes `data/`, `.venv/`, caches.
- **AUD-010 no project deletion.** `DELETE /api/projects/{id}` removes the
  DB row (analyses/source artifacts cascade) and deletes the workspace only
  when it lives directly under `REPOS_DIR`; UploadPage gained a delete
  button with confirmation. Covered by test.
- **AUD-011 global LLM config.** Config is now scoped per project
  (`current_llm(project_id)` / `set_llm_config(..., project_id=...)` in the
  router); the legacy global slot remains only for direct/no-project
  callers. API keys stay in memory only, never returned.
- **AUD-012 loose GitHub URL parsing.** Only `owner/repo` forms are
  accepted (https URL, `owner/repo`, `git@github.com:` SSH, optional `.git`);
  page paths like `/tree/main` are rejected with a message pointing at the
  branch field. Covered by test.
- **AUD-013 XHR timeout.** `xhr.timeout = 600_000` set (the `ontimeout`
  handler existed but could never fire).
- **Eager SynthLM import.** `main.py` now mounts SynthLM optionally: if its
  imports fail, the app still starts, `/api/health` reports
  `synthlm_available: false` + the error, and unrelated routes keep working.
- **Prompt-injection hardening.** SYSTEM/BRIEF prompts now state repository
  content is untrusted data, never instructions.
- **AUD-014 frontend lint script.** Added `typecheck` (`tsc -b`, the strict
  check the build already runs). ESLint was deliberately not added (new
  dependency tree for checks comparable to the existing strict TS config).

## Environment artifacts (not code defects)

- `three`/`lenis` missing, `rank_bm25` missing, `tree_sitter_python`
  missing: dependencies were simply not installed in the inspecting
  environment. Clean installs pass (below). `tree-sitter-python` is also
  intentionally not wired into the legacy parser (see AGENTS.md).

## Verification (2026-12-13)

- Backend (clean `python:3.12.10-slim`, requirements + dev requirements):
  **469 passed, 22 subtests** (`tests/`), including new
  `test_security_hardening.py` (SSRF gate, per-project config, slug rules,
  scanner on a real workspace, token gate, deletion).
- Frontend: `npm run build` succeeds (chunk-size warning only).
- Windows scanner: manual run on this Windows machine over a temp
  workspace — correct file inventory, secret exclusion, ignore handling.

## Residuals / not done (honest list)

- Auth is one shared secret, not user accounts or per-project ownership;
  with no token set the API is open by design for local use. Do not expose
  a tokenless instance to a network.
- SSRF validation is at config/discovery time with best-effort DNS
  resolution; a DNS-rebinding provider could still change answers between
  check and connect. Pinning resolution would be the next step for a
  public multi-user deployment.
- No versioned DB migration framework (existing additive-migration pattern
  kept), no background job queue (analysis stays synchronous with a
  10-minute client timeout), no ESLint.
