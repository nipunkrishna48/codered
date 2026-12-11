# Clavicule API Inventory

**Reconciled:** 2026-12-12

**Source of truth:** fetched `origin/integration/unified-backend` at `6f749633c3141cbc6007c2031f4cf0a79099fd93`.

**Branch boundary:** local `feature/clavicule-frontend` remains at `ba56821148e4b63ae0bc235790bc87bacc9f6b95`; the API/source additions described here are not merged into that worktree.

The HTTP routes below are declared in `backend/app/main.py`. Existing HTTP DTOs remain in `backend/app/models/schemas.py`; the canonical source contract is `backend/app/analysis/contracts.py`. New route implementations do not add Pydantic `response_model` declarations.

## Legacy DTOs

```text
ProjectResponse {
  id: string, name: string,
  source_type: "zip" | "github" | "demo",
  source_url: string | null = null,
  status: "pending" | "processing" | "completed" | "failed",
  created_at: string, updated_at: string,
  error_message: string | null = null, is_demo: boolean = false
}
AnalysisSummary {
  project_id, project_name: string, is_demo=false,
  total_files, source_files, total_lines, total_functions, total_classes,
  total_methods, total_dependencies, total_calls, confirmed_edges,
  inferred_edges: integer,
  languages: LanguageStat[], frameworks: string[],
  entry_points: object[], config_files: string[],
  most_connected_modules: ConnectedModuleStat[],
  critical_components: ConnectedModuleStat[],
  recent_activity: AnalysisActivityItem[]
}
LanguageStat = { language: string, files: integer, lines: integer, percentage: number }
ConnectedModuleStat = {
  id, name, file_path: string, in_degree, out_degree: integer,
  total_connections: integer, centrality: number, reason: string
}
AnalysisActivityItem = { step, detail, timestamp: string }
```

`AnalysisSummary.entry_points` is currently generic dictionaries; unified producer entries contain `node_id`, `file_path`, `name`, and `reason`. The HTTP `/analysis` response includes all summary properties plus `engine: "unified-i1"`, `analysis_status: "completed" | "partial"`, and `source_snapshot_id`; those extra fields are not declared in the base `AnalysisSummary` model.

```text
FileTreeNode = {
  name, path: string, type: "file" | "directory",
  language: string | null = null, size=0, lines=0, symbol_count=0,
  children: FileTreeNode[] | null = null
}
FileContentResponse = {
  path, language, content: string, lines: integer, symbols: GraphNode[]=[]
}
ExecutionFlowResponse = { entry_points: ExecutionFlowEntry[], total_flows: integer }
ExecutionFlowEntry = {
  entry_id, name, file_path: string, line_start: integer, reason: string,
  confidence: "confirmed" | "inferred", steps: ExecutionStep[]
}
ExecutionStep = {
  id, node_id, name, node_type, file_path: string,
  line_start, depth: integer, inferred=false, edge_type="CALLS",
  children: ExecutionStep[]
}
ImpactReport = {
  target: GraphNode, direct_impacts: ImpactItem[],
  indirect_impacts: ImpactItem[], uncertain_impacts: ImpactItem[],
  total_affected: integer, affected_files: string[],
  risk_level: "low" | "medium" | "high" | "critical", summary: string
}
ImpactItem = {
  node_id, name, type, file_path: string, line_start: integer,
  impact_level: "direct" | "indirect" | "uncertain",
  distance: integer, path: string[], path_labels: string[], reason: string
}
```

Chat request:

```text
{
  question: string (required, 1..4000 characters),
  history: [{ role: "user" | "assistant", content: string }] = [],
  focus_node_id: string | null = null
}
```

`ChatResponse = { answer: string, mode: "llm" | "local_fallback", model_label: string, citations: Citation[], facts: string[], inferences: string[], related_node_ids: string[] }`.
`Citation = { file_path: string, line: integer, symbol: string | null, snippet: string | null }`.

## Canonical source artifact

`GET /api/projects/{project_id}/analysis-bundle` returns the persisted canonical `AnalysisBundle` as JSON (`Response` with media type `application/json`). The canonical producer is `backend/app/analysis/pipeline.py` and integration is coordinated by `backend/app/services/unified.py`.

`AnalysisBundle` extends the strict schema-v2 `Artifact`:

```text
AnalysisBundle {
  schemaVersion: "2.0",
  analyzerVersion: string,
  languages: string[],
  files: FileRecord[],
  nodes: Node[],
  edges: Edge[],
  facts: Fact[],                 # discriminated by kind
  capabilities: Capability[],
  diagnostics: Diagnostic[],
  snapshotId: "source:" + 64 lowercase hex
}
FileRecord {
  path: canonical repository-relative POSIX path,
  language: string,
  sha256: 64 lowercase hex,
  sizeBytes: integer >= 0,
  lineCount: integer >= 0,
  parseStatus: "pending" | "parsed" | "partial" | "failed" | "unsupported"
}
Node {
  id, type, name, qualifiedName: nonempty strings,
  language: string | null,
  source: SourceReference | null,
  attrs: NodeAttrs
}
Edge {
  id, sourceId, targetId: nonempty strings,
  type: EdgeKind,
  status: "resolved" | "inferred" | "unresolved",
  evidence: SourceReference[],
  attrs: EdgeAttrs
}
```

Additional contract details:

- `Node.type` includes repository/directory/file/module/package, class/interface/type, function/method/procedure, field/parameter/variable/constant/component, basic block, API endpoint, database/table, external system/symbol, configuration, service, and test.
- `Edge.type` includes `CONTAINS`, `IMPORTS`, `DEPENDS_ON`, `EXTENDS`, `IMPLEMENTS`, `CALLS`, `HANDLES`, `REQUESTS`, `FLOWS_TO`, `DATA_FLOWS_TO`, `READS`, `WRITES`, `CONFIGURES`, and `REFERENCES`.
- `SourceReference = { file, startLine, endLine, startByte?, endByte? }`; paths are safe relative POSIX paths, lines are one-based inclusive, and byte offsets occur as a half-open pair.
- The bundle stores source facts and references, not source text. `/files/content` is the separate read-only source-content response.
- `EdgeAttrs` can carry `resolutionReason`, `candidateIds`, `siteIds`, `dependencyKind`, and bounded extension metadata. `resolved` means supported by static evidence under resolver assumptions; `inferred` is a plausible binding with a reason; `unresolved` points to an `unknown` placeholder and has a reason.
- `Fact` variants are `IMPORT_SITE`, `CALL_SITE`, `ANNOTATION`/`DECORATOR`, `LITERAL`, `CONTROL_IR`, `DATA_ASSIGNMENT`, `DATA_ARGUMENT`, and `DATA_RETURN`. Facts preserve source-site evidence even when no relationship resolves.
- `Capability = { language, name, status, reason?, file?, grammarVersion?, testedConstructs[] }`, with capability names parsing, definitions, imports, callSites, callResolution, controlFlow, dataFlow and statuses supported/partial/unsupported.
- `Diagnostic` carries stable code, severity, single-line message, optional file/source/language and attrs.
- Contracts use strict validation, reject unknown fields, and bound metadata. The `snapshotId` ties the source inventory to analyzer versions/options. It is not a substitute for source bytes or cryptographic authorship.

The bundle is the canonical source-backed result. It is stored with a digest and checked against the stored intelligence and summary `source_snapshot_id`. Unified `/files/content` also checks the current file hash against the analyzed inventory and returns 409 when the source has changed.

## GraphData compatibility projection

Existing `/graph`, `/dependencies`, and `/call-graph` return legacy `GraphData`:

```text
GraphData = { nodes: GraphNode[], edges: GraphEdge[] }
GraphNode {
  id, type: "file" | "module" | "class" | "function" | "method",
  name, label, file_path,
  line_start=1, line_end=1, language?, signature?, docstring?,
  inferred=false, metrics: { in_degree, out_degree, centrality,
    lines_of_code, is_entry_point }, metadata={}
}
GraphEdge {
  id, source, target,
  type: "IMPORTS" | "CONTAINS" | "CALLS" | "DEPENDS_ON" | "INHERITS",
  inferred=false, line?, label?
}
```

`backend/app/services/projection.py::project_graph` validates the bundle and creates a lossy, confirmed-only compatibility view:

- Only canonical edges with `status == "resolved"` and supported graph types are projected; `EXTENDS` maps to `INHERITS`.
- Cross-file resolved imports produce `DEPENDS_ON` file edges and, if both files have one explicit module, a module dependency edge.
- Derived dependency-edge IDs are mapped to their original canonical edge IDs in `intelligence.dependencyOrigins`.
- Inferred/unresolved canonical edges and their source evidence are not encoded in GraphData. Projected GraphEdge `inferred` remains false; unified summary `inferred_edges` is zero.

GraphData is not the canonical AnalysisBundle, and its limited edge vocabulary is not the complete canonical contract.

## Legacy DTOs: GraphData reference

The legacy `GraphNode` shape is `{ id, type, name, label, file_path, line_start=1, line_end=1, language?, signature?, docstring?, inferred=false, metrics, metadata={} }`. Its `type` is file/module/class/function/method; metrics are in/out degree, centrality, lines of code, and entry-point flag. `GraphEdge` contains id/source/target, legacy relationship type, inferred=false, optional line and label.

## Intelligence and architecture response

`GET /api/projects/{project_id}/intelligence` returns the integrated metadata object from `backend/app/services/unified.py`:

```text
{
  manifests: [{ file: string, kind: string, name: string | null }],
  diagnostics: [{ code: string, file?: string }],
  frameworks: [{
    name: string, category: string, confidence: number, evidence: string[]
  }],
  sourceSnapshotId: string,
  analysisStatus: "completed" | "partial",
  projection: "confirmed-internal-v1",
  manifestHashes: { [relativeManifestPath: string]: sha256 },
  architecture: ArchitectureReport | null,
  dependencyOrigins: { [projectedEdgeId: string]: canonicalEdgeId[] },
  sourceDiagnosticCounts: { [diagnosticCode: string]: integer }
}
```

Manifests are gathered during the unified scan. Current registered detectors are Python web (FastAPI, Flask, Django, Uvicorn from `pyproject.toml`) and Node frontend (React, Vite, Next, Vue from `package.json`). `INVALID_MANIFEST` diagnostics omit invalid parsed content. This integrated endpoint is distinct from the standalone `run_read_only_intelligence` helper.

The nested `ArchitectureReport` is serialized from `dataclasses.asdict(ArchitectureAnalyzer(index).analyze())` and has:

```text
{
  total_modules: integer,
  total_dependencies: integer,
  circular_dependencies: string[][],
  highly_coupled_modules: string[],
  isolated_modules: string[],
  architectural_violations: ArchitectureFinding[],
  findings: ArchitectureFinding[],
  dependency_data_available: boolean
}
ArchitectureFinding = {
  finding_id, category, severity, title, description: string,
  affected_nodes: string[], evidence: object, confidence: number
}
```

It analyzes module nodes joined by projected `DEPENDS_ON` edges. The unified pipeline passes no layer rules, so layer-policy violations are not configured by this invocation. On `RecursionError`, `architecture` is null and an `ARCHITECTURE_DEPTH_LIMIT` diagnostic is appended. There is no separate architecture endpoint.

## Source-analysis language and extraction coverage

`backend/app/analysis/languages.py` detects source language/grammar variants for Python, JavaScript/JSX, TypeScript/TSX, Java, C, C++, C#, Go, Rust, PHP, Ruby, Kotlin, Swift, COBOL, and FORTRAN. Detection is not a claim of equivalent semantic extraction.

`backend/app/analysis/adapters.py::AdapterRegistry.core` registers semantic extractors for Python (`python_ast` and `tree_sitter`), ECMAScript JavaScript/JSX/TypeScript/TSX (`tree_sitter`), and Java (`tree_sitter`). The fallback `ParseOnly` declares other semantic capabilities unsupported and returns no semantic extraction. Capability records in the bundle report per-file/language support and tested constructs; parser and extractor completeness can be partial.

The unified pipeline (`backend/app/services/unified.py`) scans/indexes the approved workspace and analyzes statically; it does not execute repository code. It integrates `backend/project_intelligence` manifest inspection, then persists canonical source data, the GraphData projection, and intelligence metadata.

## HTTP route inventory

All success responses use FastAPI's default 200 status. `{project_id}` is a path string. Query constraints below are enforced by FastAPI (invalid/missing values return 422).

| Method and path | Request | Response / behavior |
|---|---|---|
| `GET /api/health` | None | `{ status: "ok", service: "codebase-intelligence-api", timestamp: ISO-8601 }`. |
| `GET /api/projects` | None | `ProjectResponse[]`. |
| `GET /api/projects/{project_id}` | None | `ProjectResponse`; 404 if missing. |
| `POST /api/projects/demo` | No body | Creates bundled demo and runs unified analysis; returns `ProjectResponse`. |
| `POST /api/projects/upload` | Multipart `file` (.zip) | ZIP upload, extraction and unified analysis; returns `ProjectResponse`. Invalid archive 400; oversized upload 413. |
| `POST /api/projects/github` | JSON `{ url: string (min 3), branch?: string \| null }` | Acquires public GitHub archive and runs unified analysis; returns `ProjectResponse`; download/extraction errors 400. |
| `GET /api/projects/{project_id}/analysis` | None | Legacy `AnalysisSummary` fields plus `engine: "unified-i1"`, `analysis_status: "completed" \| "partial"`, and `source_snapshot_id`. |
| `GET /api/projects/{project_id}/analysis-bundle` | None | Canonical `AnalysisBundle` JSON; 404 if legacy project has no unified artifact; 409 if project is not completed; 500 if persisted artifact integrity validation fails. |
| `GET /api/projects/{project_id}/intelligence` | None | Intelligence object above; same missing-project/not-ready/legacy-artifact/integrity errors as `/analysis-bundle`. |
| `GET /api/projects/{project_id}/search?q={q}` | Required `q`, length 1–256 | `SearchResult[]`, each `{ node: GraphNode, score: number, match_type: "exact" \| "case_insensitive_exact" \| "prefix" \| "substring" \| "fuzzy" }`. Handler searches projected GraphData with default limit 20; no type/file/limit query filters are exposed. |
| `GET /api/projects/{project_id}/traversal?node_id={id}&direction={direction}&relationship={type}&depth={n}` | Required `node_id`; `direction` is `upstream\|downstream`, default `downstream`; `relationship` is `CALLS\|IMPORTS\|DEPENDS_ON\|INHERITS\|CONTAINS`, default `CALLS`; `depth` integer 0–16, default 5. | `GraphNode[]` in deterministic breadth-first order. Unknown projected node 404. Depth zero returns no reached nodes. |
| `GET /api/projects/{project_id}/workflow?node_id={id}&depth={n}` | Required `node_id`; `depth` integer 0–16, default 4. | `WorkflowSummary = { start_node: GraphNode \| null, reachable_function_count: integer, reachable_function_ids: string[], terminal_reachable_nodes: GraphNode[], maximum_discovered_depth: integer, depth_limited: boolean }`. Unknown/non-function/non-method node 404. |
| `GET /api/projects/{project_id}/graph` | None | Full legacy `GraphData` projection. |
| `GET /api/projects/{project_id}/dependencies` | None | Dependency `GraphData` projection. |
| `GET /api/projects/{project_id}/call-graph` | None | Call-graph `GraphData` projection. |
| `GET /api/projects/{project_id}/execution-flow` | None | Existing `{ entry_points: ExecutionFlowEntry[], total_flows: integer }` tree response; not the new `WorkflowSummary`. |
| `GET /api/projects/{project_id}/files` | None | `{ tree: FileTreeNode[], file_count: integer }`. |
| `GET /api/projects/{project_id}/files/content?path={relative_path}` | Required `path`, min length 1 | `FileContentResponse = { path, language, content, lines, symbols: GraphNode[] }`; unified source mutation 409. |
| `GET /api/projects/{project_id}/impact?node_id={id}` | Required `node_id`, min length 1 | Existing `ImpactReport` DTO; fixed `modify` behavior, depth five. No duplicate/new impact endpoint. |
| `POST /api/projects/{project_id}/chat` | `{ question (1–4000 chars), history: ChatMessageInput[] = [], focus_node_id?: string \| null }` | Existing `ChatResponse` DTO. |
| `WS /ws/projects/{project_id}` | WebSocket connection | Heartbeat `{ type: "heartbeat" }` every 15 seconds; `_run_analysis_pipeline` broadcasts progress `{ project_id, stage, progress, detail }` using `analyzing`, `persisting`, `completed`, and `failed` stages. |

Analysis-backed endpoints return 404 for missing projects and 409 while project analysis is not completed. New `/search`, `/traversal`, and `/workflow` call `_confirmed_index`, which builds the index from persisted GraphData and excludes `inferred` GraphEdges. Since the unified GraphData projection only contains resolved edges, these endpoints operate on confirmed projected relationships, not all canonical bundle edges.

## Change impact and workflow distinctions

- The existing `/impact` endpoint calls `compute_impact_analysis` and returns legacy `ImpactReport` groups (`direct_impacts`, `indirect_impacts`, `uncertain_impacts`). It does not expose `ChangeImpactAnalyzer`'s full file-change/options/report contract. With the unified confirmed-only graph projection, canonical inferred/unresolved edges do not contribute to this result.
- `/workflow` returns the compact `WorkflowSummary` from `WorkflowAnalyzer.get_workflow_summary`, traversing projected `CALLS` edges. It reports reachable functions, terminal nodes, depth and truncation, not a path list.
- `/execution-flow` remains a separate endpoint, built by `_build_execution_flows`, and returns nested `ExecutionStep` trees.
- Search results are ranked graph-projection node matches; source facts and canonical edge evidence are not included in the search response.

## Legacy endpoint errors and framework routes

- `GET /api/projects/{project_id}` returns 404 for a missing project.
- Analysis-backed legacy routes return 404 for a missing project and 409 when the analysis is not ready. The artifact routes use 409 `"Analysis not ready."`; the legacy helper includes current project status in its detail.
- ZIP import returns 400 for invalid filenames or extraction errors and 413 when uploaded bytes exceed `MAX_UPLOAD_SIZE_BYTES`. GitHub import returns 400 for acquisition/extraction validation errors.
- `/files/content` returns 404 for unavailable or non-inventory files and 409 when unified analyzed file content has changed. Its route maps workspace/file `OSError` to 404 and `ValueError` to 409; no 403 mapping is present in the current route.
- `/impact` returns 404 for an unknown node; project-not-ready is 409.
- `/chat` returns 404 for a missing project and 409 when analysis is not ready.
- Request validation errors use FastAPI's standard 422 response.

FastAPI's generated docs routes are enabled: `GET /openapi.json`, `GET /docs`, `GET /docs/oauth2-redirect`, and `GET /redoc`. They are framework-generated, not business endpoints.

## Graph and project intelligence capability-to-route map

| Capability | Implementation | What is exposed |
|---|---|---|
| Graph lookup by ID/name/type/file, incoming/outgoing edges and edge type | `backend/app/graph_engine/indexes.py` (`GraphIndex`) | Returned graph payloads and internal route adapters; no standalone index endpoint. |
| Upstream/downstream traversal, shortest path, neighbors | `backend/app/graph_engine/traversal.py` | `/traversal` exposes one direction, one supported relationship and bounded depth, returning reached nodes. Shortest path and neighbor APIs remain internal. |
| Ranked node-name/label matching | `backend/app/graph_engine/search.py` (`SymbolSearchEngine`) | `/search` exposes `q` only with engine default result limit 20. Optional type/file/limit controls and matching against canonical facts are not exposed. Match classes: exact, case-insensitive exact, prefix, substring, fuzzy. |
| Module cycles, coupling, isolated modules, optional layer assignment/rules | `backend/app/graph_engine/architecture.py` | `ArchitectureReport` is nested in `/intelligence`. It uses module nodes and `DEPENDS_ON`; unified invocation supplies no layer rules. |
| Entry-point discovery, workflow summary, shared functions | `backend/app/graph_engine/workflow.py` | `/workflow` exposes one function/method summary and depth. Discovery/shared-function APIs remain internal; `/execution-flow` is a different helper and DTO. Neither is a runtime trace. |
| Node/file modify/delete impact with relationship/depth options | `backend/app/graph_engine/change_impact.py` | Existing `/impact` delegates through `compute_impact_analysis` and adapts to legacy `ImpactReport`; route exposes only node `modify` impact at fixed depth five. File-wide and configurable options remain internal. |
| Manifest scan (`package.json`, `pyproject.toml`, `pom.xml`, `docker-compose.yml`, `compose.yml`) | `backend/project_intelligence/manifests/scanner.py` | Integrated unified scan is exposed through `/intelligence`. Records are `{ file, kind, name }`; names are extracted from package.json, pyproject.toml, Maven pom.xml; compose manifests are recorded with null name. Scanner skips `.git`, `.venv`, `venv`, `node_modules`, `__pycache__`, `dist`, and `build`. |
| Framework detectors | `backend/project_intelligence/frameworks/detectors.py` | `/intelligence` exposes registered Python-web (`pyproject.toml`) and Node-frontend (`package.json`) matches with adapter name/category, confidence `min(0.95, 0.6 + 0.1 × evidence_count)`, and evidence strings. |
| Standalone read-only intelligence pipeline | `backend/project_intelligence/services/pipeline.py` | `run_read_only_intelligence` returns `{ target, manifests, frameworks }`, but is not a route and is not the entry point called by `main.py`. The unified pipeline uses shared inventory inspection and registry functionality. |
| Safe workspace path resolution and bounded text read | `backend/project_intelligence/services/workspace_guard.py` | Internal to project-intelligence helpers; no direct endpoint. Unified API uses separate approved-workspace/file-reading helpers. |

Graph-engine utilities are not inherently public API. The frontend should depend on HTTP response shapes rather than assume every internal Python method is callable remotely.

## Contract files and sample status

- `backend/app/analysis/contracts.py` is the runtime source for canonical models.
- `contracts/analysis-bundle-schema.json` and `contracts/graph-schema.json` are generated by `backend/app/analysis/export_schema.py`.
- `contracts/README.md` labels the v2 contracts “proposed for team review”; it describes `GraphSnapshot` enrichment/provenance fields but the current unified producer constructs/persists `AnalysisBundle`, not `GraphSnapshot`.
- `contracts/sample-bundle.json`, `contracts/sample-graph.json`, and `docs/examples/m5-analysis-bundle.json` are hand-labeled/mock examples, not evidence that the analyzer emitted those records.
- `backend/tests/test_unified_backend.py` exercises canonical bundle/intelligence retrieval, snapshot agreement, persistence integrity and source mutation behavior. No calls to the new search/traversal/workflow routes were found in the inspected route-test set.
- `backend/tests/test_project_intelligence.py` covers safe path resolution/reads, traversal and sensitive-file rejection, read-size limits, scanning supported manifest formats, skipped directories, registered framework adapters, registry behavior, and preservation of workspace files for the standalone read-only pipeline.
- Graph-engine unit tests exist in `backend/tests/test_graph_index.py`, `test_graph_search.py`, `test_graph_traversal.py`, `test_architecture.py`, `test_workflow.py`, and `test_change_impact.py`.
- Tests were inspected as implementation evidence; they were not run for this documentation-only reconciliation.

The frontend `frontend/src/types/api.ts` describes legacy DTOs only; it has no canonical `AnalysisBundle`, intelligence, search, traversal, or workflow types. `frontend/src/api/client.ts` has no corresponding methods for the new routes.
