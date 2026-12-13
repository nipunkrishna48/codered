# Clavicule Frontend Audit

**Reconciled:** 2026-12-12

**Backend source reviewed:** `origin/integration/unified-backend` at `6f749633c3141cbc6007c2031f4cf0a79099fd93`

**Feature worktree:** `feature/clavicule-frontend` at `ba56821148e4b63ae0bc235790bc87bacc9f6b95`

The local feature worktree is behind the fetched unified-backend source revision. The audit below describes the fetched source-of-truth branch, not code merged into the feature worktree. No application source or API was changed.

## Executive summary

The frontend remains the existing React 18 / TypeScript single-page application: Landing, Import, and a nine-tab Dashboard. Its screens and API client have not been updated to consume the unified-analysis interfaces. The client still hard-codes the hosted CodeRed API origin, and Vite's local `/api` and `/ws` proxies are bypassed by its absolute URLs.

The latest unified backend now exposes the canonical source `AnalysisBundle`, project intelligence (including the architecture report), ranked symbol search, graph traversal, and workflow summaries. These coexist with legacy DTO-based views. The canonical bundle is the evidence-rich source artifact; the `GraphData` endpoints are explicitly a lossy, confirmed-only compatibility projection. The new routes currently have no frontend methods, TypeScript types, or UI.

## Frontend architecture and existing screens

There is no URL router. `frontend/src/main.tsx` mounts `App` in `StrictMode`; `frontend/src/App.tsx` holds `landing`, `upload`, and `dashboard` screen state. `DashboardShell` holds active-tab state. Neither screen nor tab selection is deep-linkable or browser-history navigable.

| Screen / component | File | Current responsibility |
|---|---|---|
| Landing | `frontend/src/components/LandingPage.tsx` | Marketing/features, section anchors, import/demo actions, hard-coded sample graph illustration. |
| Import | `frontend/src/components/UploadPage.tsx` | ZIP and public GitHub import, six recent completed projects, browser-side upload progress, demo action. |
| Dashboard shell | `frontend/src/components/DashboardShell.tsx` | Project navigation, loads analysis/graph/dependencies/call graph/execution flow/files via `Promise.all`, composes tabs. |
| Overview | `frontend/src/components/OverviewView.tsx` | Summary metrics, languages/parser-framework labels, connected-module chart, config files, entry points, critical components, activity. |
| Graph canvas | `frontend/src/components/GraphCanvas.tsx` | Shared React Flow/Dagre architecture/dependency/call-graph views, local search and filters, inspector, source and impact actions. |
| Execution flow | `frontend/src/components/ExecutionFlowView.tsx` | Existing execution-flow DTO, entry selection, expandable static call tree and source navigation. |
| Impact | `frontend/src/components/ImpactAnalysisView.tsx` | Target selection and legacy `/impact` report. |
| Source explorer | `frontend/src/components/SourceExplorerView.tsx` | File tree/search and Monaco editor configured read-only, file and line navigation. |
| AI Tutor | `frontend/src/components/AiTutorView.tsx` | `/chat` Q&A, citations, facts and inferences. |
| Settings | `frontend/src/components/SettingsView.tsx` | Informational project/parser/safety diagnostics and import action; no editable settings. |
| Logo | `frontend/src/components/Logo.tsx` | Existing CodeAtlas/Intel and Team Eternals mark. |
| React entry point | `frontend/src/main.tsx` | Mounts `App` in `StrictMode`. |
| App/API/types | `frontend/src/App.tsx`, `frontend/src/api/client.ts`, `frontend/src/types/api.ts` | `App` owns screen, selected-project, demo loading/error state and transitions; API file has HTTP/XHR calls; types cover current legacy response DTOs. |
| Styling/document | `frontend/src/index.css`, `frontend/index.html` | Tailwind/global dark theme and browser title/root element. |

Dashboard tabs remain `overview`, `architecture`, `dependencies`, `call-graph`, `execution-flow`, `impact`, `ai-tutor`, `source`, and `settings`.

## Backend exposure versus frontend surface

| Capability | Current HTTP exposure on unified-backend | Frontend status |
|---|---|---|
| Canonical source analysis and source evidence | `GET /api/projects/{project_id}/analysis-bundle` | No client method, type, or view. |
| Manifest/framework intelligence and architecture report | `GET /api/projects/{project_id}/intelligence` | No client method, type, or view. Overview's simple `frameworks` labels still come from the legacy summary contract. |
| Ranked symbol search | `GET /api/projects/{project_id}/search?q=...` | No endpoint call. Existing graph search is client-side substring filtering of the loaded GraphData. |
| Directed traversal | `GET /api/projects/{project_id}/traversal` | No endpoint call. |
| Workflow summary | `GET /api/projects/{project_id}/workflow` | No endpoint call. Existing `/execution-flow` remains a separate tree-shaped response. |
| Graph compatibility projection | `GET /api/projects/{project_id}/graph`, `/dependencies`, `/call-graph` | Used by existing GraphCanvas. Projection omits non-resolved canonical edges and carries no canonical source evidence. |
| Change impact | Existing `GET /api/projects/{project_id}/impact?node_id=...` | Used by ImpactAnalysisView and graph inspector. It remains the legacy `ImpactReport`; no new impact route was added. |
| File/source browsing | Existing `/files`, `/files/content` | Used by SourceExplorerView. For unified analyses, file content is checked against the analyzed hash; a changed file returns 409. |

The unified pipeline produces both canonical and compatibility data. `backend/app/services/unified.py` calls the canonical analysis pipeline, manifest inspection, and `project_graph`; it persists the canonical bundle and intelligence alongside the legacy dashboard records. The API returns them through separate routes. There is no separate `/architecture` route: the architecture report is nested in `/intelligence`.

The existing summary's `frameworks` labels are assembled by parser-level configuration/import heuristics. They are distinct from `project_intelligence`'s manifest-derived framework matches, which include category, confidence, and evidence and are now returned by `/intelligence`.

## Canonical evidence, projection, and certainty

- `backend/app/analysis/contracts.py` defines strict schema-v2 records. `AnalysisBundle` contains `snapshotId`, schema/analyzer versions, languages, file inventory and hashes, source-backed nodes, status-bearing edges, source facts, capability declarations, and diagnostics.
- Source facts include import/call sites, annotations/decorators, literals, control IR, assignments, arguments, and returns. `SourceReference` records canonical repository-relative POSIX path, one-based inclusive line range, and optional half-open byte range.
- Canonical `Edge.status` distinguishes `resolved`, `inferred`, and `unresolved`. Evidence ranges, site IDs, candidate IDs, and a reason for inferred/unresolved decisions are represented in the bundle. This is richer than legacy `GraphEdge.inferred: boolean`.
- The source snapshot ID is content/version/options-derived. The persisted bundle and intelligence include a matching `sourceSnapshotId`; retrieval checks artifact digests and snapshot agreement. This is integrity/provenance metadata, not proof of cryptographic authorship.
- `backend/app/services/projection.py` deliberately emits a **lossy, confirmed-only** `GraphData` view: only `resolved` source edges of supported legacy types are mapped; `EXTENDS` maps to `INHERITS`; resolved cross-file imports also create derived `DEPENDS_ON` file/module edges. Canonical source evidence and unresolved/inferred relationships are not represented in this projection.
- Derived dependency-edge IDs map back to canonical relationship IDs in `intelligence.dependencyOrigins`. This origin map is not currently consumed by the UI.
- Unified summaries report `inferred_edges: 0` because the projection is confirmed-only. Existing GraphCanvas can visually distinguish an inferred legacy GraphEdge if one is supplied, but that does not make the canonical inferred/unresolved facts visible.
- The Source Explorer can read an approved file and navigate to a line, but it does not display bundle facts, edge evidence, capability coverage, diagnostics, canonical IDs, snapshot provenance, or dependency origins.

## Intelligence response and reports

`GET /api/projects/{project_id}/intelligence` returns the persisted intelligence object, currently containing:

```text
{
  manifests: [{ file, kind, name }],
  diagnostics: [{ code, file? }],
  frameworks: [{ name, category, confidence, evidence[] }],
  sourceSnapshotId,
  analysisStatus: "completed" | "partial",
  projection: "confirmed-internal-v1",
  manifestHashes: { [relativePath]: sha256 },
  architecture: ArchitectureReport | null,
  dependencyOrigins: { [projectedDependencyEdgeId]: canonicalEdgeId[] },
  sourceDiagnosticCounts: { [diagnosticCode]: count }
}
```

The architecture report comes from `ArchitectureAnalyzer` over the projected graph and includes module/dependency counts, cycles, highly coupled and isolated modules, architectural violations, findings, and `dependency_data_available`. The unified pipeline constructs the analyzer without layer rules, so it does not configure layer-policy violations. A `RecursionError` produces `architecture: null` and an `ARCHITECTURE_DEPTH_LIMIT` diagnostic. These are real results, not frontend mocks.

## Other frontend integration findings

- `frontend/src/api/client.ts` still uses `https://codered-backend-w22s.onrender.com`; `frontend/vite.config.ts`'s relative `/api` and `/ws` proxies are therefore unused by current calls.
- The UI does not subscribe to `/ws/projects/{project_id}`. Upload progress only observes the XHR upload; analysis-stage labels are not WebSocket-driven.
- `health()` and `getProject(id)` wrappers exist but the UI does not call them. New bundle/intelligence/search/traversal/workflow wrappers are also absent.
- Dashboard `Promise.all` fails as a group when one of its six requests fails; it has no retry action. Recent project-list failure is silently swallowed.
- “Architecture” currently means graph browsing from `/graph`, not display of the `ArchitectureReport`. The workflow tab consumes `/execution-flow`, not the new `WorkflowSummary`.
- GraphCanvas caps visible nodes at 160 after client-side filtering. Its search is not the backend ranked search.
- There is no source-edit UI. The Monaco editor is read-only. Repository import/demo creation remains an explicit write to the backend project store.

## Existing control status

Controls with callbacks are wired to local state, source navigation, or an API request. API-backed controls still depend on the configured backend being available and returning the expected contracts.

| Area | Controls | Status / limits |
|---|---|---|
| Landing | Capabilities, How it works, Engine Stack anchors | Work as section links. |
| Landing | Try demo project actions | Call `POST /api/projects/demo`; loading is shown while pending; successful project opens dashboard; failure is dismissible. |
| Landing | Explore your codebase actions | Switch to import screen. |
| Landing | Sample graph nodes | Hover changes highlighted illustration node; static, not queryable. |
| Import | Back, demo, ZIP/GitHub tabs | Back/demo callbacks are wired; tabs switch local form state. Backend required for demo/import. |
| Import | ZIP drop zone/file-picker and Start Analysis | Selects `.zip`; browser rejects non-ZIP and files over 50 MiB; submit calls upload API and reports XHR upload percentage. Analysis-stage progress is not WebSocket-driven. |
| Import | GitHub URL/branch and Fetch & Analyse | Locally checks non-empty URL, posts URL and optional branch; backend errors are rendered. |
| Import | Recent repository cards | Open a completed project when listing succeeds; list failure is silently ignored. |
| Dashboard shell | Logo, Landing Page, Switch / Upload | Navigate between local screens; no route/history update. |
| Dashboard shell | Nine sidebar tabs | Change active tab in local state. |
| Dashboard shell | Quick search | Client-side graph filtering; not universal search. Typing on Overview switches to Architecture; typing on another tab does not switch views. |
| Overview | Architecture/dependency/flow/impact navigation, config-file and entry/component file buttons | Navigate to the associated tab or source file. |
| Graph canvas | Search, node-type and edge-type filters, isolate, layout toggle, fit-to-view, React Flow zoom/pan/minimap | Work on the loaded graph in-browser; filters apply to the current dataset. Rendered graph is capped at 160 nodes after filtering. |
| Graph inspector | Node click, close, incoming/outgoing neighbor selection, Open Source, Impact Check | Work on selected graph data; source/impact actions navigate to views; Impact Check calls legacy API. |
| Execution flow | Entry-point selection, expand/collapse, Source/Open buttons | Use loaded flow data and navigate to source file/line. |
| Impact | Candidate search and target selection, Source buttons, affected-file buttons | Search/selection are local; selecting a target requests a new legacy impact report; source actions open Source. |
| Source explorer | Directory expand/collapse, file search, file selection, symbol jump buttons | Work on loaded tree and fetch selected file; Monaco is read-only and line navigation/highlighting is implemented. |
| AI Tutor | Starter questions, input and Ask, citation buttons | Submit to `/chat`; displays answer/citations/facts/inferences; citation buttons navigate to source. |
| Settings | Import New Repository | Opens import screen. Other content is informational, not editable. |
| Error banners | Dismiss demo error | Clears local error message. |

No rendered `<button>` identified in the inspected component tree lacks an `onClick`/submit action. The top-bar status pill and profile/team icon are not buttons and do not perform actions.

## Backend capabilities not fully represented by the frontend

The frontend does not consume canonical bundle evidence, framework-match confidence/evidence, architecture findings, backend ranked symbol search, graph traversal, workflow summaries, dependency-origin mappings, or source capability/diagnostic records. Existing `/execution-flow` and `/impact` views cover their own legacy DTOs, not every exported graph-engine operation.

Some capabilities remain internal even on the unified branch: shortest-path and neighbor operations in `GraphTraversalEngine`; `SymbolSearchEngine` filters and result-limit options beyond the HTTP wrapper; `WorkflowAnalyzer` discovery/shared-function helpers; configurable/file-wide `ChangeImpactAnalyzer` options; and standalone `run_read_only_intelligence`. The integrated `/intelligence` route does use the manifest scanner and registered framework adapters, but the standalone pipeline itself is not a route.

Project detail `/api/projects/{project_id}` and health `/api/health` have client wrappers but no UI call. The WebSocket progress/heartbeat route is not used. No project-delete, backend-settings, graph-export, or source-edit endpoint was found in the route set.

## Existing visual system

React components use Tailwind utility classes, a dark palette with violet/amber accents, Lucide icons, Framer Motion on Landing, Recharts for an Overview chart, React Flow/Dagre for graphs, and Monaco for source. Global base and graph-specific dark styles are in `frontend/src/index.css`; `frontend/tailwind.config.js` and `frontend/postcss.config.js` configure the toolchain. Most styling values are inline utility classes rather than a named Clavicule design system.

## Branding references

The Clavicule branding work remains outstanding. Existing references include:

- `README.md`: “CodeAtlas Intel”, “Team Eternals”, Unisys Problem Statement 02, CodeRed'26, GitHub Pages `/codered/` URL.
- `frontend/index.html`: Browser title “Eternals — Codebase Intelligence & Visualisation Platform”; generated copy in `frontend/dist/index.html`.
- `frontend/src/components/Logo.tsx`: Visible CodeAtlas, Intel, and “by Team Eternals”.
- `frontend/src/components/LandingPage.tsx`: CodeRed/team badge and footer identity; feature copy includes demo/product claims.
- `frontend/src/components/DashboardShell.tsx`: Profile icon tooltip “Team Eternals”.
- `backend/app/main.py`: FastAPI title/description and CodeRed API description; demo project named FinPulse Payment & Ledger (Demo).
- `backend/app/__init__.py`: “Codebase Intelligence Platform Backend” comment.
- `backend/app/services/demo_repo.py`: FinPulse sample-repository names and internal code/docs. Treat as demo content, separately from primary app identity.
- `frontend/vite.config.ts`: `/codered/` deployment base; only change if the deployment location changes.
- `.github/workflows/deploy-pages.yml`: generic GitHub Pages deployment workflow; artifact is `frontend/dist`.
- `frontend/dist/index.html`: generated title; update source and regenerate during implementation, not by hand.
- `frontend/package.json` and `frontend/package-lock.json`: generic `codebase-intelligence-frontend` package identity; update together only if package identity is changed.
- `frontend/src/api/client.ts`: `codered-backend` hostname.

## Recommended frontend structure

Keep existing feature behavior while separating shared shell and feature data:

```text
frontend/src/
  app/                 # shell, navigation, selected project
  components/layout/   # header/sidebar/page frame
  components/ui/       # shared controls and state components
  features/
    projects/ overview/ graph/ execution-flow/ impact/ source/
    intelligence/      # canonical bundle, manifest and architecture views
    tutor/              # optional product decision
  services/             # configured API transport and endpoint methods
  types/                # DTO and canonical-analysis types
  styles/               # shared theme tokens
```

This is a recommendation, not an existing layout. Keep the canonical bundle and GraphData DTO as distinct types and data sources.
