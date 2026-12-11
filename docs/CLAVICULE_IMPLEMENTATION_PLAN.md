# Clavicule Frontend Implementation Plan

**Reconciled:** 2026-12-12

**Source reviewed:** `origin/integration/unified-backend` at `6f749633c3141cbc6007c2031f4cf0a79099fd93`.

**Feature worktree:** `feature/clavicule-frontend` at `ba56821148e4b63ae0bc235790bc87bacc9f6b95` (source additions are not merged into this worktree).

Documentation reconciliation only. No application source, API, or contract was changed.

## Product direction

Build Clavicule as a read-only, interactive codebase intelligence workspace. Keep repository ingestion explicit; make browsing and analysis views read-only. Use API-backed evidence only. Do not treat the hand-labeled contract fixtures as live project analysis or implement mock metrics.

Keep the two backend representations distinct:

1. `AnalysisBundle` is the canonical, source-backed contract with facts, evidence ranges, relationship resolution statuses, capabilities, diagnostics, and source snapshot identity.
2. `GraphData` is the existing frontend-compatible, lossy projection containing only resolved supported edges and no canonical evidence/provenance.

## Current constraints and prerequisites

- The feature frontend still hard-codes the hosted CodeRed API origin in `frontend/src/api/client.ts`; Vite's `/api` and `/ws` proxies are bypassed. Environment-based HTTP/WebSocket configuration remains the first implementation prerequisite.
- Backend capabilities already exist on the fetched unified-backend branch: canonical bundle, integrated manifest/framework/architecture intelligence, symbol search, graph traversal, and workflow summaries. Do not add duplicate backend endpoints.
- The current feature checkout is at `ba56821`; the source reviewed is newer at `6f74963`. The reports describe the newer source contract, but source code must not be assumed present on the feature branch until it is updated through the team's normal branch integration process.
- The frontend still uses old DTOs and does not call the five new routes. The three top-level screens and nine tabs remain as audited.
- The canonical contract JSON samples are explicitly hand-labeled mocks. The v2 JSON schemas are proposed-for-review artifacts; the Pydantic models and producer code are authoritative for current runtime behavior.
- `GraphSnapshot` is defined in `backend/app/analysis/contracts.py` and has an exported schema, but current unified analysis persists `AnalysisBundle` plus a separate intelligence object. No `GraphSnapshot` instance is produced by `unified.py`.

## Recommended implementation sequence

### Phase 0 — Branch and contract baseline

- Align the feature worktree with the intended integration commit before wiring frontend callers; preserve the rule against duplicate endpoints.
- Treat `/analysis-bundle` as the canonical source artifact and `/graph`, `/dependencies`, `/call-graph` as compatibility DTOs. Keep separate TypeScript types and parsing paths.
- Use the exact source of truth from `backend/app/analysis/contracts.py`, `backend/app/models/schemas.py`, `backend/app/services/projection.py`, and `backend/app/services/unified.py`.
- Do not use contract sample JSON as runtime fixtures or user-facing data.

**Acceptance:** the frontend targets the actual merged API version and distinguishes canonical data from the legacy projection.

### Phase 1 — API transport and status

- Configure one base URL for HTTP and WebSocket traffic. Default local requests to same-origin `/api` and `/ws` so Vite proxies work; allow deployed builds to set an explicit API base through environment configuration.
- Preserve existing client methods and request/response compatibility; retain useful HTTP detail and distinguish network failure from backend HTTP errors.
- Use `GET /api/health` for a real connection state; do not render simulated availability.
- Prepare an API-layer WebSocket URL using `ws:` locally and `wss:` for HTTPS, consistent with the HTTP backend origin.

**Acceptance:** local proxy and configured deployment host both work without source edits; health state is based on actual responses; API failures remain distinguishable.

### Phase 2 — Clavicule shell and source-backed overview

- Apply the approved Clavicule identity and keep the existing three-screen workflow, improving shared shell/data boundaries without redesigning unsupported features.
- Add project state/DTO handling for unified summary metadata (`engine`, `analysis_status`, `source_snapshot_id`) while retaining existing `AnalysisSummary` fields.
- Add a project intelligence panel using the real `/intelligence` response: manifest rows, detector confidence/evidence, diagnostics, source snapshot linkage, and architecture report.
- Distinguish “not detected”, “not analyzed”, partial analysis, missing legacy artifact, and request failure.

**Acceptance:** every displayed manifest/framework/architecture value comes from the real intelligence response; no fallback fixture is presented as analysis.

### Phase 3 — Canonical bundle and evidence-aware exploration

- Add TypeScript definitions for the v2 AnalysisBundle from the runtime contract, including source refs, facts, capabilities, diagnostics, edge status, and snapshot ID.
- Use `/analysis-bundle` where source evidence or resolution status is required; validate or safely handle the versioned payload and explain unsupported/partial capabilities.
- Keep evidence navigation explicit: source path and exact line/byte ranges are provenance, not runtime execution proof. Use the existing read-only `/files/content` route for source content; respect its changed-file 409 response.
- Avoid conflating source `inferred`/`unresolved` relationships with projected `GraphEdge.inferred`; only the bundle preserves all resolution status and evidence.

**Acceptance:** evidence presented in UI traces to actual bundle records and file locations; stale source is surfaced, not silently shown as current.

### Phase 4 — Graph/search/traversal/workflow views

- Continue to use the existing GraphData routes for React Flow compatibility and explain the confirmed-only projection.
- Wire ranked search to `/search?q=...`; its current HTTP contract searches projected node names/labels with a default 20-result cap. Do not claim it searches all canonical facts or returns evidence.
- Wire directional relationship traversal to `/traversal` with the supported relationship enum and depth 0–16. Present the returned GraphNode list as breadth-first reachability, not paths.
- Wire `/workflow` to a separate workflow summary view; keep it distinct from the tree-shaped `/execution-flow` result.
- Display source confirmation/provenance separately from topology; use `intelligence.dependencyOrigins` when explaining derived `DEPENDS_ON` edges.

**Acceptance:** each panel maps to its existing route and response contract; filters/options match actual endpoint limits; no duplicate endpoint is proposed.

### Phase 5 — Impact, scale, and usability

- Keep the existing `/impact` and UI intact unless a product decision changes labels. It remains fixed to modify/depth-five and returns the legacy `ImpactReport`; do not imply source mutation.
- Do not promise inferred-edge impact: unified GraphData is confirmed-only and excludes canonical inferred/unresolved edges.
- Make the current client-side 160-node cap visible; defer pagination/query changes until a backend contract is requested.
- Add route-backed loading/empty/error states, keyboard/accessibility checks, and responsive behavior.

**Acceptance:** users can tell which data source/report they are viewing and what relationships were excluded by the compatibility projection.

### Phase 6 — Verification

- Add frontend tests for configured base URL, HTTP error detail/network failures, WebSocket protocol/host selection, status transitions, and new API response adapters when implementation begins.
- Cover endpoint integration against the actual unified branch or an approved test service. Existing backend integration tests cover canonical bundle/intelligence persistence and integrity; route-test coverage for search/traversal/workflow should be confirmed before treating those routes as regression-tested.
- Run `npm run build` and relevant frontend tests after code changes. Keep this reconciliation itself documentation-only.
- Regenerate `frontend/dist` only through the normal build; do not edit build output by hand.

## Recommended frontend structure

Refactor incrementally:

```text
frontend/src/
  app/                    # shell, routing, selected-project context
  components/layout/      # sidebar/header/page frame
  components/ui/          # shared controls and status/error/loading states
  features/
    projects/ overview/ graph/ execution-flow/ impact/ source/
    intelligence/         # AnalysisBundle, manifests, architecture, provenance
    search/ traversal/ workflow/
    tutor/                # optional product decision
  services/               # configured HTTP + WebSocket transport
  types/
    legacy-api.ts         # current DTO endpoints
    analysis-bundle.ts    # canonical v2 source contract
  styles/                 # named theme tokens
```

This is a recommendation only; no source files or folders were created.

## Explicit non-goals

- No application source changes in this reconciliation.
- No backend source changes, API changes, or duplicate endpoints.
- No contract changes or dependency installation.
- No mock functionality or use of the hand-labeled sample bundle as product data.
- No commit or push.
