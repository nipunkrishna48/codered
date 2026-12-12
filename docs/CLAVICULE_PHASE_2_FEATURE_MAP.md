# CLAVICULE — Phase 2 Feature-to-API-to-UI Audit

**Audit date:** 2026-12-12  
**Branch inspected:** `feature/clavicule-frontend`  
**Scope:** Current FastAPI declarations and schemas, graph/project-intelligence implementation, and every current frontend screen, component, API method, and dashboard navigation item.

## Audit boundary and summary

This is a source audit only. No backend, frontend, API, or contract implementation was changed. The only requested deliverable is this mapping document. The worktree already contains uncommitted Phase 1 frontend and generated `frontend/dist` changes; those were left untouched.

The checked-out `backend/app/main.py` currently declares the unified-analysis, intelligence, search, traversal, and workflow routes. The older `CLAVICULE_FRONTEND_AUDIT.md` and `CLAVICULE_API_INVENTORY.md` describe those routes as not yet merged into the feature worktree. That branch-boundary statement is stale for the source inspected here; this map uses the checked-out backend source as the authority.

There are 21 application-defined HTTP/WebSocket routes in the checked-out backend, mapped below. FastAPI also registers its standard `/openapi.json`, `/docs`, `/docs/oauth2-redirect`, and `/redoc` documentation routes.

**High-level result:** the backend already exposes most requested features, but the frontend still uses the legacy dashboard DTOs. Existing UI/API integration covers ingestion, summary, graph projections, execution-flow trees, source browsing, legacy impact reports, tutor chat, and health status. The frontend has no client methods, response types, or screens for `/analysis-bundle`, `/intelligence`, `/search`, `/traversal`, or `/workflow`. Graph indexing, shortest-path utilities, richer impact options, and some workflow helpers are internal engine operations, not public API features.

## Current frontend architecture and component inventory

The app is a React SPA with in-memory screen/tab selection, not a URL router. `main.tsx` mounts `App` in `StrictMode`. `App` switches among Landing, Import, and Dashboard, and owns demo-project loading/error state.

| Existing file/component | Current responsibility and API relationship |
|---|---|
| `frontend/src/App.tsx` | Owns landing/upload/dashboard screen state and selected project. Landing and import demo actions call `api.createDemoProject`; successful import/demo results open the dashboard. |
| `frontend/src/components/LandingPage.tsx` | Static Clavicule landing copy and explicitly labeled illustrative graph. “Explore” switches to Import; “Try demo” calls the backend demo action through `App`. |
| `frontend/src/components/UploadPage.tsx` | Calls `api.listProjects`, `api.uploadZip`, and `api.importGithub`. ZIP selection checks extension and the 50 MiB browser limit; upload percentage is XHR byte progress. Recent projects are filtered to completed projects and capped at six. |
| `frontend/src/components/DashboardShell.tsx` | Owns dashboard tabs and loads summary, architecture graph, dependency graph, call graph, execution-flow tree, and file tree together with `Promise.all`. It consumes backend health status through `useBackendConnection`. |
| `frontend/src/components/OverviewView.tsx` | Displays `AnalysisSummary` metrics, language/framework labels, module chart, entry points, config files, critical components, and activity. Its buttons navigate to existing tabs/source locations. |
| `frontend/src/components/GraphCanvas.tsx` | Shared React Flow/Dagre canvas for architecture, dependencies, and call graph. Search, filters, isolate, layout, and selection operate on already loaded `GraphData`; source and impact actions call parent callbacks. Search is local name/label/file substring filtering, not `/search`. |
| `frontend/src/components/ExecutionFlowView.tsx` | Renders the existing nested `ExecutionFlowResponse`, entry selection, expandable static call tree, confidence/inferred labels, and source navigation. It does not call `/workflow`. |
| `frontend/src/components/ImpactAnalysisView.tsx` | Filters candidate nodes locally and calls `api.getImpact` when a target is selected. It auto-selects a candidate when available and renders direct/indirect/uncertain impact groups. |
| `frontend/src/components/SourceExplorerView.tsx` | Uses the file tree loaded by the shell; calls `api.getFileContent` when a file is selected. Provides local filename filtering, read-only Monaco, symbol jumps, and line navigation. |
| `frontend/src/components/AiTutorView.tsx` | Calls `api.chat`; renders answers, citations, facts, inferences, and source-navigation actions. This is the existing backend chat feature; the separate local-SLM analyst lives in `SynthLMView.tsx`. |
| `frontend/src/components/SynthLMView.tsx` | Calls `api.synthlm.*` (state, index, chat, pipeline, drive, tree, annotate, handoff, report, selftest, llm config). Renders the local read-only analyst: indexed stats, three answer modes, streamed answers, verified citation chips that open Source Explorer, repository tree with folder annotations, detected runbook commands, held-out evaluation card, self-test table, and LLM provider configuration. |
| `frontend/src/components/SettingsView.tsx` | Informational project/parser/safety view and import action. No settings API or mutation is called. |
| `frontend/src/components/Logo.tsx` | Static brand mark; no API call. |
| `frontend/src/api/BackendConnectionProvider.tsx` | Calls `api.health` with a five-second timeout and polls every 30 seconds; exposes connected, connecting, disconnected, and error states. |
| `frontend/src/api/client.ts` | Existing typed HTTP/XHR methods listed below. No methods exist for the five unified feature routes. |
| `frontend/src/api/config.ts` | Shared HTTP/WebSocket base configuration; not a feature endpoint. |
| `frontend/src/api/projectSocket.ts` | Defines a progress WebSocket connector, message parser, status callbacks, and reconnection. No current component imports or invokes it. |
| `frontend/src/types/api.ts` | Defines current legacy DTO types. It lacks canonical bundle, intelligence, ranked search, traversal, and workflow response types. |
| `frontend/src/index.css`, `frontend/tailwind.config.js`, `frontend/index.html` | Shared visual system, styles, and browser identity; no API calls. |

### Existing dashboard navigation

| Navigation item | Current view/behavior | Existing backend call | Phase 2 mapping |
|---|---|---|---|
| Workspace — Overview | `OverviewView` | `/analysis` is loaded by the shell | Keep the legacy overview; optionally show analysis status/snapshot fields once the client type includes the actual extra response fields. |
| Workspace — Architecture | `GraphCanvas` architecture mode | `/graph` | Keep topology browsing here; show the separate architecture report from `/intelligence` in a distinct report panel rather than presenting the graph as that report. |
| Workspace — Dependencies | `GraphCanvas` dependency mode | `/dependencies` | Keep existing graph; add traversal actions only when wired to `/traversal`. |
| Workspace — Call Graph | `GraphCanvas` call-graph mode | `/call-graph` | Keep the legacy projected call graph; expose static workflow summary separately through `/workflow`. |
| Workspace — Execution Flow | `ExecutionFlowView` | `/execution-flow` | Preserve the tree DTO and its states. Do not substitute `/workflow`; the response contracts and semantics differ. |
| Workspace — Change Impact | `ImpactAnalysisView` | `/impact?node_id=...` | Preserve legacy report; communicate its fixed modify/depth behavior and confirmed-projection limitations. |
| Workspace — Source Explorer | `SourceExplorerView` | `/files` is shell-loaded; `/files/content?path=...` on selection | Keep read-only source navigation; later connect canonical evidence to source references without treating the bundle as source text. |
| Intelligence — Symbol Search | Currently routes to Architecture and focuses the graph’s local filter | None (local filtering only) | Wire a real search interaction to `/search`; accurately label results as ranked projected-node name/label matches. |
| Intelligence — Project Intelligence | Disabled placeholder, explicitly says its backend data is not surfaced here | None | Wire a real view/panel to `/intelligence`; do not enable the placeholder until the request and its states are implemented. |
| Intelligence — AI Tutor | `AiTutorView` | `POST /chat` | Preserve the existing chat API, citations, and fallback-mode disclosure. |
| Intelligence — SynthLM | `SynthLMView` | `/api/projects/{id}/synthlm/*` | Local read-only SLM analyst over the same extracted workspace: verified citations, deterministic 0-token routes, repository tree, runbook, evaluation, self-test, and a user-configurable larger LLM for Auto/Drive modes. See the Stage 3 update. |
| System — Settings | `SettingsView` | None | Keep informational; no settings endpoint exists. |

There is no project-delete, source-edit, project-settings, graph-export, or dedicated architecture endpoint in the current route set. Do not add controls implying those operations exist.

## HTTP and WebSocket route-to-UI mapping

Successful HTTP routes below use FastAPI’s default 200 response unless noted. Common error conventions are detailed after the table. `project_id` is a path string.

| Backend endpoint and request | Response contract | Current or proposed UI interaction | Loading, empty, success, and error handling |
|---|---|---|---|
| `GET /api/health` — no parameters | `{status, service, timestamp}`; current service value is `codebase-intelligence-api`. | **Current:** application-wide connection badge through `BackendConnectionProvider`. | **Current:** connecting on check, connected only for `status: "ok"`, disconnected on network/timeout, error on HTTP/invalid health response. Five-second timeout, 30-second polling. |
| `GET /api/projects` — no parameters | `ProjectResponse[]`. A project contains id/name, source type (`zip`, `github`, `demo`), source URL, status, timestamps, optional error, and `is_demo`. | **Current:** Import → Recent repositories; list completed projects, select a card to open Dashboard. | **Current:** success renders cards or “No completed repositories yet”; errors are shown. There is no separate list-loading state, so the empty state can appear before the request settles. **Phase 2:** add an explicit loading state before treating an empty list as a confirmed empty result. |
| `GET /api/projects/{project_id}` — path only | `ProjectResponse`; 404 if missing. | **Current:** `api.getProject` exists but is unused. **Proposed:** project-header refresh/details only if a real use case needs a current server record. | Not currently called. If used: loading, project-not-found/error, and success states; do not infer status from local state alone. |
| `POST /api/projects/demo` — no body | Creates a persisted bundled demo project, runs unified analysis, then returns `ProjectResponse`. | **Current:** Landing/Import “Try demo project” actions in `App`. | **Current:** loading text/disabled action, successful project opens Dashboard, API failure is dismissible. The endpoint creates a real backend demo workspace; it is not a mock response. |
| `POST /api/projects/upload` — multipart field `file`, a `.zip`; backend byte limit 50 MiB | `ProjectResponse` after extraction and analysis finish. Invalid filename/archive is 400; upload over limit is 413. Extraction also has backend expanded-size and file-count limits. | **Current:** Import → ZIP picker/drop zone → submit. `api.uploadZip` uses XHR and reports uploaded bytes. | **Current:** selection validation, upload byte progress, request error, and dashboard on successful response. The UI’s scanning/parsing/building stage labels are not populated from server stages. The backend returns only after analysis completes. |
| `POST /api/projects/github` — JSON `{url: string, branch?: string \| null}`; `url` minimum length 3 | `ProjectResponse` after archive acquisition and analysis; validation/acquisition errors use 400, invalid request shape uses 422. | **Current:** Import → Public GitHub URL and optional branch → Fetch and analyze. | **Current:** required-URL validation, importing state, backend error text, dashboard on success. There is no separate server analysis-progress feed in this form. |
| `GET /api/projects/{project_id}/analysis` — path only | Legacy `AnalysisSummary` plus actual extra keys `engine: "unified-i1"`, `analysis_status: "completed" \| "partial"`, and `source_snapshot_id`. Summary includes counts, languages, framework strings, entry points, config files, connected/critical components, and activity. | **Current:** shell request; `OverviewView` displays summary fields. | **Current:** shell-wide loading/error state; Overview renders returned values. **Contract gap:** `frontend/src/types/api.ts` does not declare the three extra keys. Framework strings here are not the richer `/intelligence.frameworks` records. |
| `GET /api/projects/{project_id}/analysis-bundle` — path only | Canonical strict schema-v2 `AnalysisBundle`: schema/analyzer versions, languages, file inventory, canonical nodes/edges, source facts, capabilities, diagnostics, and `snapshotId`. Source references contain relative file and one-based line ranges, with optional byte ranges. Bundle contains evidence, not source text. | **Not wired. Proposed:** evidence-aware Source Explorer or a dedicated Analysis Evidence panel; use selected source references to open `/files/content`. Keep this type separate from lossy `GraphData`. | **Proposed:** loading; section-level empty states for no facts/diagnostics; success with snapshot/provenance; error for request failure. Legacy project artifact missing is 404, analysis not ready 409, integrity failure 500. |
| `GET /api/projects/{project_id}/intelligence` — path only | `{manifests, diagnostics, frameworks, sourceSnapshotId, analysisStatus, projection, manifestHashes, architecture, dependencyOrigins, sourceDiagnosticCounts}`. Framework rows have `name`, `category`, `confidence`, and `evidence[]`. Architecture is a report or null. | **Not wired. Proposed:** enable Project Intelligence as a real page/panel. Show manifests and framework evidence, diagnostics, snapshot/projection metadata, and the nested architecture report. | **Proposed:** loading; empty states per section; success distinguishes no detection from partial analysis; errors distinguish HTTP/network. Same missing legacy artifact 404, not-ready 409, integrity 500 behavior as bundle. `architecture: null` is a report condition, not a request error. |
| `GET /api/projects/{project_id}/search?q={q}` — required `q`, length 1–256 | `SearchResult[]`, each `{node: GraphNode, score: number, match_type}` where match type is exact, case-insensitive exact, prefix, substring, or fuzzy. Default result cap is 20. Searches projected node `name` and `label`. | **Not wired. Proposed:** Symbol Search page/palette; type a query and open a result in the graph/source inspector. | **Proposed:** debounced or submit loading; empty query validation; empty results; ranked success list; 404/409 and network errors. There is no route-level result limit, file/type filter, or canonical-fact/concept search parameter. |
| `GET /api/projects/{project_id}/traversal?node_id=...&direction=...&relationship=...&depth=...` — required node ID; direction defaults to downstream and is upstream/downstream; relationship defaults to `CALLS` and accepts one of `CALLS`, `IMPORTS`, `DEPENDS_ON`, `INHERITS`, `CONTAINS`; depth defaults to 5 and is bounded 0–16 | `GraphNode[]` in deterministic breadth-first reachability order; it is not a path list. Unknown projected node is 404; invalid query values are 422. | **Not wired. Proposed:** selected-node “Explore upstream/downstream” action in graph inspector with direction, one relationship, and depth controls. | **Proposed:** per-action loading; depth-zero/no-neighbor empty state; reachable-node success list; 404 for stale/unknown node; 409 for analysis not ready; validation/network errors. |
| `GET /api/projects/{project_id}/workflow?node_id=...&depth=...` — required node ID; depth defaults to 4, bounded 0–16 | `WorkflowSummary`: `start_node`, `reachable_function_count`, `reachable_function_ids`, `terminal_reachable_nodes`, `maximum_discovered_depth`, `depth_limited`. It follows projected `CALLS` edges for a function or method. | **Not wired. Proposed:** static workflow summary action for a selected function/method, separate from the existing Execution Flow tree. | **Proposed:** loading; zero-reachable/terminal state; summary success with depth-limit notice; 404 if node is absent or not a function/method; 409/422/network error. This is a static graph approximation, not runtime execution tracing. |
| `GET /api/projects/{project_id}/graph` — path only | Full compatibility `GraphData = {nodes: GraphNode[], edges: GraphEdge[]}`. | **Current:** Dashboard shell loads it for Architecture mode. | **Current:** covered by shell-wide loading/error; GraphCanvas filters the loaded projection. If no nodes, provide a truthful empty graph state. Analysis not ready is 409; missing project is 404. |
| `GET /api/projects/{project_id}/dependencies` — path only | Dependency compatibility `GraphData`. | **Current:** Dashboard shell loads it for Dependencies mode. | Same shell-wide states; graph-empty state on no nodes/edges; common analysis errors. |
| `GET /api/projects/{project_id}/call-graph` — path only | Function/method call-graph compatibility `GraphData`. | **Current:** Dashboard shell loads it for Call Graph mode. | Same shell-wide states; graph-empty state on no nodes/edges; common analysis errors. |
| `GET /api/projects/{project_id}/execution-flow` — path only | `{entry_points: ExecutionFlowEntry[], total_flows}`. Each entry includes name, file, line, reason, confidence and nested `ExecutionStep[]`; steps carry node/file/line/depth/inferred/edge type and children. | **Current:** Dashboard shell loads it; Execution Flow navigation selects entries, expands the tree, and opens source locations. | **Current:** shell-wide loading/error; explicit empty entry-point state; success renders static flow. Do not label it as runtime tracing or as the `/workflow` response. |
| `GET /api/projects/{project_id}/files` — path only | `{tree: FileTreeNode[], file_count}`; tree nodes include name/path/type/language/size/lines/symbol count/children. | **Current:** Dashboard shell loads the tree for Source Explorer. | **Current:** shell-wide loading/error. **Proposed:** explicit empty-tree state and retry/error messaging if needed. |
| `GET /api/projects/{project_id}/files/content?path={relative_path}` — required relative `path`, min length 1 | `FileContentResponse = {path, language, content, lines, symbols: GraphNode[]}`. Missing/unavailable path is 404; changed unified source is 409; malformed/missing query is 422. | **Current:** Source Explorer selection and symbol/line jumps call `api.getFileContent`. | **Current:** per-file loading/error and read-only editor; a changed-file 409 must be surfaced as stale-source state, not silently treated as current content. Empty content is a valid response state. |
| `GET /api/projects/{project_id}/impact?node_id=...` — required node ID, minimum length 1 | Legacy `ImpactReport`: target, direct/indirect/uncertain `ImpactItem[]`, affected count/files, risk level, and summary. Unknown node is 404. | **Current:** Impact Analysis target selection and GraphCanvas “Impact Check” call the endpoint. | **Current:** loading, request error, selected report, empty groups, and affected-file/source links. The route has no change-type/depth/relationship query controls; adapter fixes modify and depth five. |
| `POST /api/projects/{project_id}/chat` — JSON `{question: string (1–4000), history: [{role, content}] = [], focus_node_id?: string \| null}` | `ChatResponse = {answer, mode, model_label, citations, facts, inferences, related_node_ids}`; citations carry file/line and optional symbol/snippet. | **Current:** AI Tutor starter prompts/input/Ask; citations open source. `focus_node_id` is supported by API but current caller does not send one. | **Current:** empty prompt guidance, request loading, error banner, answer/facts/inferences/citations. Success `mode` must remain visible; backend may use `llm` or `local_fallback`. The separate SynthLM routes are documented in the Stage 3 update and are not part of this chat contract. |
| `WS /ws/projects/{project_id}` — WebSocket path only | Server sends heartbeat `{type: "heartbeat"}` every 15 seconds and analysis progress `{project_id, stage, progress, detail}`. Current pipeline stages are `analyzing`, `persisting`, `completed`, and `failed`. | **Not consumed by a component.** `projectSocket.ts` has a compatible progress shape/parser and connection states, but no consumer. | **Client helper:** connecting/connected/disconnected/error with exponential reconnect; ignores heartbeat and forwards progress. **Integration blocker:** import/demo POSTs generate the project ID server-side and await analysis before returning `ProjectResponse`; the frontend therefore cannot subscribe to this WebSocket during that same analysis using the current HTTP contract. Do not fabricate stage events or add new event types. |

### Common API errors and state implications

- Missing project: 404. Analysis-backed endpoints while processing or otherwise not completed: 409. FastAPI request validation: 422.
- ZIP import: 400 for invalid archive/name or extraction validation; 413 for a ZIP exceeding `MAX_UPLOAD_SIZE_BYTES` (50 MiB). The backend also has extracted-size, file-count, and per-file read/parse limits.
- Bundle/intelligence routes additionally return 404 when a legacy project has no unified artifact and 500 when persisted artifact integrity validation fails.
- File content may return 404 when unavailable and 409 when unified source no longer matches the analyzed snapshot.
- Existing `ApiError` differentiates HTTP, network, timeout, response-format, and abort errors; most UI surfaces display the message but do not offer a common retry control.

## Graph Intelligence capability audit

| Capability | Actual backend behavior and public exposure | Frontend status and honest Phase 2 mapping |
|---|---|---|
| Graph indexing | `GraphIndex` builds in-memory lookups by node ID/name/type/file, incoming/outgoing edge, and edge type. Route helpers construct it from saved GraphData; `_confirmed_index` excludes `inferred` edges. There is no index CRUD/search endpoint. | Existing graph views use already returned GraphData; no frontend index API exists. Do not invent `/index` or expose Python class methods as routes. |
| Symbol search | `/search` ranks projected node name/label matches; query only, default 20 results. It supports exact/case-insensitive/prefix/substring/fuzzy matching internally. | Current search controls are client-side filters. Add a real `/search` caller and list only returned nodes; do not claim full-text, source-fact, or concept search. |
| Concept search | No separate concept-search route or canonical fact-search route. The canonical bundle contains facts, but `/search` does not search them. | No “concept search” backend feature should be shown as available until a route/contract exists. |
| Architecture analysis | `ArchitectureAnalyzer` runs during `analyze_workspace`; report is nested at `/intelligence.architecture`. It reports module/dependency counts, cycles, highly coupled and isolated module IDs, findings, violations, and data availability. It uses module `DEPENDS_ON` edges. Unified invocation supplies no layer rules; a recursion limit may yield null plus `ARCHITECTURE_DEPTH_LIMIT`. | Current “Architecture” is the `/graph` topology canvas, not this report. Show a distinct architecture report in Project Intelligence or a clearly separate Architecture panel. There is no `/architecture` endpoint. |
| Dependency traversal | `/traversal` exposes one direction, one relationship enum value, and bounded depth; result is breadth-first reachable nodes. | Not called today. Add selected-node context actions with only supported controls; distinguish reachability from direct edges and paths. |
| Upstream/downstream exploration | Same `/traversal` route with `direction=upstream` or `downstream`. | Map to selected-node inspector and a result list/graph highlight. No dedicated endpoint per direction. |
| Shortest path | `GraphTraversalEngine.shortest_path` is an internal directed graph utility returning node IDs; it has no HTTP route. | No API-backed shortest-path action can be wired. Do not invent a URL or present it as a backend response. Any client-side derivation would be a separate, explicitly scoped feature, not part of this route mapping. |
| Workflow summary | `/workflow` follows projected `CALLS` relationships for one function/method and returns reachability/count/terminal/depth data. Entry discovery and shared-function helpers exist internally but are not separate endpoints. | No caller exists. Add a separate static workflow summary action/view; preserve the `/execution-flow` tree as a distinct feature. |
| Execution flow | `/execution-flow` returns nested static entry-point steps. Backend helper discovers entry points and builds a tree; it does not execute code or report runtime telemetry. | Existing Execution Flow tab already renders it. Preserve confirmed/inferred labels and state that it is static. |
| Change-impact analysis / blast radius | Public `/impact` adapts `ChangeImpactAnalyzer` to legacy `ImpactReport`; it accepts only `node_id` and fixes change type to modify and depth to five (file targets include their indexed content). Internal analyzer supports node/file change, modify/delete, relationship selection and depth, but those options are not exposed by the route. Risk is a static heuristic. | Existing Impact view uses the route. Preserve its disclosure and report shape. Do not add delete/depth/filter controls as backend options unless an endpoint contract is added. |
| Graph confidence/evidence | Canonical bundle records edge status (`resolved`, `inferred`, `unresolved`) and source evidence; GraphData is a lossy confirmed-only projection from resolved supported edges. Derived `DEPENDS_ON` edges have an origin map in intelligence. | Existing views see GraphData only. Use `/analysis-bundle` and `/intelligence.dependencyOrigins` when displaying provenance; do not infer canonical certainty from the legacy `GraphEdge.inferred` flag. |

Search/traversal/workflow operate on projected GraphData and do not provide evidence or canonical facts. Results are not a complete view of every canonical node/edge kind.

## Project Intelligence and workspace-analysis audit

- **Workspace analysis:** imports/demo are the entry points. `analyze_workspace` scans the approved workspace statically, runs the canonical source pipeline, builds GraphData, summary, file tree, execution flow, manifest/framework information, and architecture report, then persists artifacts. There is no standalone HTTP `/workspace`, `/analyze`, or `/scan` endpoint.
- **Manifest inventory:** integrated scan recognizes `package.json`, `pyproject.toml`, `pom.xml`, `docker-compose.yml`, and `compose.yml`; manifest rows are `{file, kind, name}`. Compose manifests are recorded with null name. Manifest scanner skips `.git`, virtualenvs, `node_modules`, `__pycache__`, `dist`, and `build`. Invalid manifests are omitted from parsed content and recorded as `INVALID_MANIFEST` diagnostics.
- **Framework detection:** `/intelligence.frameworks` contains adapter matches with category, confidence, and evidence. Registered adapters are `python-web` (signals found in `pyproject.toml`: FastAPI, Flask, Django, Uvicorn) and `node-frontend` (signals found in `package.json`: React, Vite, Next, Vue). These are evidence-backed adapter matches, not a guarantee of runtime framework use. `AnalysisSummary.frameworks` is a simpler combined list from parser/config heuristics and manifest matches; it is not interchangeable with the intelligence rows.
- **Architecture report:** included in the same `/intelligence` response, not separately fetched. `dependency_data_available: false` or `architecture: null` must be shown as analysis availability/limitation, not fabricated findings.
- **Snapshot and origins:** `sourceSnapshotId`, `manifestHashes`, `dependencyOrigins`, `sourceDiagnosticCounts`, `projection`, and `analysisStatus` support provenance/diagnostics. They should be kept separate from display labels and linked to the bundle snapshot.
- **Standalone Project Intelligence pipeline:** `run_read_only_intelligence` and its safe workspace helper are Python functions, not FastAPI routes. The current `/intelligence` response is produced by unified workspace analysis; do not expose the standalone function as if it were an HTTP endpoint.

## Existing frontend API methods and coverage

| Current client function | Route | Current usage |
|---|---|---|
| `api.health` | `GET /api/health` | Used by `BackendConnectionProvider`. |
| `api.listProjects` | `GET /api/projects` | Used by Import recent-project list. |
| `api.getProject` | `GET /api/projects/{id}` | Defined but not called by current components. |
| `api.createDemoProject` | `POST /api/projects/demo` | Used by Landing/Import demo actions. |
| `api.uploadZip` | `POST /api/projects/upload` | Used by ZIP form; XHR upload-byte progress. |
| `api.importGithub` | `POST /api/projects/github` | Used by public GitHub form. |
| `api.getAnalysis` | `GET /api/projects/{id}/analysis` | Used by Dashboard shell. |
| `api.getGraph` | `GET /api/projects/{id}/graph` | Used by Dashboard shell. |
| `api.getDependencies` | `GET /api/projects/{id}/dependencies` | Used by Dashboard shell. |
| `api.getCallGraph` | `GET /api/projects/{id}/call-graph` | Used by Dashboard shell. |
| `api.getExecutionFlow` | `GET /api/projects/{id}/execution-flow` | Used by Dashboard shell. |
| `api.getFiles` | `GET /api/projects/{id}/files` | Used by Dashboard shell. |
| `api.getFileContent` | `GET /api/projects/{id}/files/content?path=...` | Used by Source Explorer. |
| `api.getImpact` | `GET /api/projects/{id}/impact?node_id=...` | Used by Impact view. |
| `api.chat` | `POST /api/projects/{id}/chat` | Used by AI Tutor; optional focus node is not currently passed. |
| Missing methods | `/analysis-bundle`, `/intelligence`, `/search`, `/traversal`, `/workflow` | No client method or response type currently exists. |

The `projectSocket.ts` helper is separate from `api`; repository search found no component usage. It parses the backend progress payload and heartbeat without inventing event types, but current synchronous import responses create the project ID too late for the frontend to subscribe to that operation’s in-flight progress. XHR upload percentage is real transport progress; current pipeline-step labels are not server-reported stages.

## Integration gaps and guardrails for review

1. Add separate TypeScript contracts/adapters for `AnalysisBundle`, intelligence, search, traversal, and workflow; do not widen `GraphData` to impersonate canonical evidence.
2. Wire Symbol Search to `/search`; clarify its result scope and the API’s 20-result default.
3. Surface Project Intelligence and the nested architecture report from `/intelligence`; distinguish missing legacy artifacts, partial analysis, absent detection, and request failure.
4. Add selected-node traversal and workflow actions using only actual route parameters/limits. Keep traversal reachability, shortest path, workflow summary, and execution-flow tree semantically distinct.
5. Keep existing impact endpoint constraints visible. File-wide/delete/configurable impact support is internal-only under the current API.
6. Preserve current working import, dashboard, source, impact, and tutor flows. Do not add mock values, duplicate endpoints, or speculative controls. Local SLM integration arrived afterwards as an independent, additive unit (Stage 3).
7. Decide how to handle real-time ingestion progress before promising it: the current server generates the project ID and returns only after analysis, while progress messages are sent during the request. Frontend-only wiring cannot subscribe to that project’s progress with the current request/response contract.

No Phase 2 implementation was started as part of this audit. Findings are ready for review before implementation.

## Stage 2 update — Project Intelligence UI

The preceding audit records the frontend baseline before Phase 2 implementation. Stage 2 now enables the Project Intelligence navigation item and loads `GET /api/projects/{project_id}/intelligence` in a dedicated view when selected. The view surfaces framework confidence/evidence, manifest records and hashes, workspace provenance, architecture report fields and findings, dependency origins, analysis status, and both intelligence and source diagnostic data. Loading, retryable errors, empty results, partial analysis, unavailable dependency data, and a null architecture report are represented from the backend response. Symbol Search, Graph Traversal, and Workflow Intelligence remain unimplemented.

## Stage 3 update — SynthLM local analyst

SynthLM is the user's own local SLM codebase analyst, merged as an independent unit. Its code lives in `backend/app/synthlm/` (vendored from the standalone `E:\claude-lab\codered` project, attribution headers kept) and is registered on `app.main`. It reads the project's already-extracted workspace from SQLite (`project.root_path`); it never re-clones, never writes to the repo, and never executes project code. The other three engines do not import it.

### Routes (`/api/projects/{project_id}/synthlm/*`)

| Route | Purpose |
|---|---|
| `GET /state` | Indexed stats, model/tag presence, current LLM config, cached runbook. |
| `POST /index` | Build (or `rebuild`) the tree-sitter + BM25 index. |
| `POST /chat` | Direct mode: deterministic routes or the local SLM, streamed as NDJSON. |
| `GET /snippet` | Snippet for a `path:line` citation. |
| `POST /handoff` | Build a compact handoff brief from a question/answer/citations. |
| `GET /llm/models` | Local Ollama tags plus the configured provider. |
| `POST /llm/config` | Set kind/base URL/model/key; pings it. Loopback URLs map to the container host. |
| `POST /llm/discover` | List models for a provider. |
| `POST /llm/disconnect` | Clear the provider. |
| `POST /pipeline`, `/pipeline/stream` | Auto mode: synthLM retrieves and answers, the connected LLM writes the final answer from the brief. |
| `POST /drive` | Drive mode: the connected LLM asks synthLM sub-questions, reads cited answers, then answers. Bounded at 6 SLM calls and closes out with cited findings if the driver stalls. |
| `POST /check` | Verify citations against the index. |
| `GET /tree` | Indexed file tree with cached folder notes. |
| `POST /tree/annotate` | Generate folder notes with the model (cached). |
| `GET /last` | Last deterministic answer. |
| `POST /selftest` | Run probe questions through the real pipeline. |
| `GET /report` | Held-out evaluation before/after plus training metadata. |

### Honest limitations

- Deterministic routes (run/commands, structure, impact, authorship, file display) cost 0 model tokens; model routes need the `synthlm` Ollama tag.
- Authorship facts need `git`; GitHub imports are ZIPs and the container has no `git`, so authorship answers refuse rather than guess.
- Provider API keys are held in backend memory only; they are never persisted or logged.
- Auto/Drive stop at the configuration step with a clear error when no larger LLM is connected.

### Tests

`backend/tests/test_synthlm.py` covers indexing, deterministic routes, guard refusal, citation verification, impact, snippet traversal, model path, repair, outage, stale re-index, per-project scoping, pipeline and drive modes, tree annotations, self-test, engine isolation, LLM config, the HTTP surface, 404/409/422, and offline providers.
