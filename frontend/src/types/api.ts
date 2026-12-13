export type ProjectStatus = "pending" | "processing" | "completed" | "failed";

export interface Project {
  id: string;
  name: string;
  source_type: "zip" | "github" | "demo";
  source_url?: string | null;
  status: ProjectStatus;
  created_at: string;
  updated_at: string;
  error_message?: string | null;
  is_demo: boolean;
}

export type NodeType = "file" | "module" | "class" | "function" | "method";
export type EdgeType = "IMPORTS" | "CONTAINS" | "CALLS" | "DEPENDS_ON" | "INHERITS";

export interface GraphNodeMetrics {
  in_degree: number;
  out_degree: number;
  centrality: number;
  lines_of_code: number;
  is_entry_point: boolean;
}

export interface GraphNode {
  id: string;
  type: NodeType;
  name: string;
  label: string;
  file_path: string;
  line_start: number;
  line_end: number;
  language?: string | null;
  signature?: string | null;
  docstring?: string | null;
  inferred: boolean;
  metrics: GraphNodeMetrics;
  metadata: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  type: EdgeType;
  inferred: boolean;
  line?: number | null;
  label?: string | null;
}

export interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export type JsonValue =
  | string
  | number
  | boolean
  | null
  | JsonValue[]
  | { [key: string]: JsonValue };

export interface JsonObject {
  [key: string]: JsonValue;
}

export type AnalysisNodeKind =
  | "REPOSITORY"
  | "DIRECTORY"
  | "FILE"
  | "MODULE"
  | "PACKAGE"
  | "CLASS"
  | "INTERFACE"
  | "TYPE"
  | "FUNCTION"
  | "METHOD"
  | "PROCEDURE"
  | "FIELD"
  | "PARAMETER"
  | "VARIABLE"
  | "CONSTANT"
  | "COMPONENT"
  | "BASIC_BLOCK"
  | "API_ENDPOINT"
  | "DATABASE"
  | "TABLE"
  | "EXTERNAL_SYSTEM"
  | "EXTERNAL_SYMBOL"
  | "CONFIGURATION"
  | "SERVICE"
  | "TEST";

export type AnalysisEdgeKind =
  | "CONTAINS"
  | "IMPORTS"
  | "DEPENDS_ON"
  | "EXTENDS"
  | "IMPLEMENTS"
  | "CALLS"
  | "HANDLES"
  | "REQUESTS"
  | "FLOWS_TO"
  | "DATA_FLOWS_TO"
  | "READS"
  | "WRITES"
  | "CONFIGURES"
  | "REFERENCES";

export interface SourceReference {
  file: string;
  startLine: number;
  endLine: number;
  startByte: number | null;
  endByte: number | null;
}

export type AnalysisParseStatus =
  | "pending"
  | "parsed"
  | "partial"
  | "failed"
  | "unsupported";

export interface AnalysisFileRecord {
  path: string;
  language: string;
  sha256: string;
  sizeBytes: number;
  lineCount: number;
  parseStatus: AnalysisParseStatus;
}

export type AnalysisResolution = "resolved" | "inferred" | "unresolved";

export interface AnalysisNodeAttributes {
  extensions: JsonObject;
  constructType: string | null;
  signature: string | null;
  placeholderKind: "unknown" | "knownExternal" | null;
}

export interface AnalysisNode {
  id: string;
  type: AnalysisNodeKind;
  name: string;
  qualifiedName: string;
  language: string | null;
  source: SourceReference | null;
  attrs: AnalysisNodeAttributes;
}

export interface AnalysisEdgeAttributes {
  extensions: JsonObject;
  resolutionReason: string | null;
  candidateIds: string[];
  siteIds: string[];
  dependencyKind: "internal" | "external" | "unknown" | null;
}

export interface AnalysisEdge {
  id: string;
  sourceId: string;
  targetId: string;
  type: AnalysisEdgeKind;
  status: AnalysisResolution;
  evidence: SourceReference[];
  attrs: AnalysisEdgeAttributes;
}

export interface AnalysisExpression {
  source: SourceReference;
  text: string | null;
  symbolIds: string[];
}

export interface AnalysisLiteralAttributes {
  extensions: JsonObject;
  literalKind: string;
  redacted: boolean;
  value: string | number | boolean | null;
}

export interface AnalysisArgument {
  expression: AnalysisExpression;
  name: string | null;
  literal: AnalysisLiteralAttributes | null;
}

export interface AnalysisInstructionGroup {
  name: string;
  instructions: AnalysisInstruction[];
}

export interface AnalysisInstruction {
  id: string;
  kind:
    | "SEQUENCE"
    | "STATEMENT"
    | "ASSIGN"
    | "CALL"
    | "IF"
    | "LOOP"
    | "SWITCH"
    | "RETURN"
    | "THROW"
    | "BREAK"
    | "CONTINUE"
    | "TRY"
    | "UNKNOWN";
  ownerId: string;
  source: SourceReference;
  supportStatus: "supported" | "partial" | "unsupported";
  condition: AnalysisExpression | null;
  groups: AnalysisInstructionGroup[];
  callSiteIds: string[];
  variableIds: string[];
  attrs: JsonObject;
}

interface AnalysisSourceFactBase {
  id: string;
  ownerId: string;
  language: string;
  source: SourceReference;
}

export interface ImportSiteFact extends AnalysisSourceFactBase {
  kind: "IMPORT_SITE";
  attrs: {
    extensions: JsonObject;
    module: string;
    syntaxKind: string;
    names: string[];
    aliases: Record<string, string>;
    relativeLevel: number | null;
  };
}

export interface CallSiteFact extends AnalysisSourceFactBase {
  kind: "CALL_SITE";
  attrs: {
    extensions: JsonObject;
    callee: string;
    syntaxKind: string;
    receiver: string | null;
    member: string | null;
    scope: string[];
    arguments: AnalysisArgument[];
    arity: number | null;
  };
}

export interface AnnotationFact extends AnalysisSourceFactBase {
  kind: "ANNOTATION" | "DECORATOR";
  attrs: {
    extensions: JsonObject;
    name: string;
    receiver: string | null;
    member: string | null;
    arguments: AnalysisArgument[];
  };
}

export interface LiteralFact extends AnalysisSourceFactBase {
  kind: "LITERAL";
  attrs: AnalysisLiteralAttributes;
}

export interface ControlFact extends AnalysisSourceFactBase {
  kind: "CONTROL_IR";
  attrs: {
    extensions: JsonObject;
    root: AnalysisInstruction;
  };
}

export interface AssignmentFact extends AnalysisSourceFactBase {
  kind: "DATA_ASSIGNMENT";
  attrs: {
    extensions: JsonObject;
    target: AnalysisExpression;
    value: AnalysisExpression;
  };
}

export interface ArgumentFact extends AnalysisSourceFactBase {
  kind: "DATA_ARGUMENT";
  attrs: {
    extensions: JsonObject;
    callSiteId: string;
    index: number;
    name: string | null;
    expression: AnalysisExpression;
  };
}

export interface ReturnFact extends AnalysisSourceFactBase {
  kind: "DATA_RETURN";
  attrs: {
    extensions: JsonObject;
    expression: AnalysisExpression | null;
  };
}

export type AnalysisFact =
  | ImportSiteFact
  | CallSiteFact
  | AnnotationFact
  | LiteralFact
  | ControlFact
  | AssignmentFact
  | ArgumentFact
  | ReturnFact;

export type AnalysisCapabilityName =
  | "parsing"
  | "definitions"
  | "imports"
  | "callSites"
  | "callResolution"
  | "controlFlow"
  | "dataFlow";

export interface AnalysisCapability {
  language: string;
  name: AnalysisCapabilityName;
  status: "supported" | "partial" | "unsupported";
  reason: string | null;
  file: string | null;
  grammarVersion: string | null;
  testedConstructs: string[];
}

export interface AnalysisDiagnostic {
  code: string;
  severity: "info" | "warning" | "error";
  message: string;
  file: string | null;
  source: SourceReference | null;
  language: string | null;
  attrs: JsonObject;
}

export interface AnalysisBundle {
  schemaVersion: "2.0";
  analyzerVersion: string;
  languages: string[];
  files: AnalysisFileRecord[];
  nodes: AnalysisNode[];
  edges: AnalysisEdge[];
  facts: AnalysisFact[];
  capabilities: AnalysisCapability[];
  diagnostics: AnalysisDiagnostic[];
  snapshotId: string;
}

export interface ManifestRecord {
  file: string;
  kind:
    | "package.json"
    | "pyproject.toml"
    | "pom.xml"
    | "docker-compose.yml"
    | "compose.yml";
  name: string | null;
}

export interface FrameworkDetection {
  name: string;
  category: string;
  confidence: number;
  evidence: string[];
}

export interface ProjectIntelligenceDiagnostic {
  code: "INVALID_MANIFEST" | "ARCHITECTURE_DEPTH_LIMIT";
  file?: string;
}

export interface ArchitectureFinding {
  finding_id: string;
  category: string;
  severity: string;
  title: string;
  description: string;
  affected_nodes: string[];
  evidence: Record<string, unknown>;
  confidence: number;
}

export interface ArchitectureReport {
  total_modules: number;
  total_dependencies: number;
  circular_dependencies: string[][];
  highly_coupled_modules: string[];
  isolated_modules: string[];
  architectural_violations: ArchitectureFinding[];
  findings: ArchitectureFinding[];
  dependency_data_available: boolean;
}

export interface ProjectIntelligenceResponse {
  manifests: ManifestRecord[];
  diagnostics: ProjectIntelligenceDiagnostic[];
  frameworks: FrameworkDetection[];
  sourceSnapshotId: string;
  analysisStatus: "completed" | "partial";
  projection: "confirmed-internal-v1";
  manifestHashes: Record<string, string>;
  architecture: ArchitectureReport | null;
  dependencyOrigins: Record<string, string[]>;
  sourceDiagnosticCounts: Record<string, number>;
}

export type SearchMatchType =
  | "exact"
  | "case_insensitive_exact"
  | "prefix"
  | "substring"
  | "fuzzy";

export interface SearchResult {
  node: GraphNode;
  score: number;
  match_type: SearchMatchType;
}

export type TraversalDirection = "upstream" | "downstream";
export type TraversalRelationship =
  | "CALLS"
  | "IMPORTS"
  | "DEPENDS_ON"
  | "INHERITS"
  | "CONTAINS";

export interface TraversalOptions {
  direction?: TraversalDirection;
  relationship?: TraversalRelationship;
  depth?: number;
}

export type TraversalResponse = GraphNode[];

export interface WorkflowSummary {
  start_node: GraphNode | null;
  reachable_function_count: number;
  reachable_function_ids: string[];
  terminal_reachable_nodes: GraphNode[];
  maximum_discovered_depth: number;
  depth_limited: boolean;
}

export interface LanguageStat {
  language: string;
  files: number;
  lines: number;
  percentage: number;
}

export interface ConnectedModuleStat {
  id: string;
  name: string;
  file_path: string;
  in_degree: number;
  out_degree: number;
  total_connections: number;
  centrality: number;
  reason: string;
}

export interface AnalysisActivityItem {
  step: string;
  detail: string;
  timestamp: string;
}

export interface AnalysisSummary {
  project_id: string;
  project_name: string;
  is_demo: boolean;
  total_files: number;
  source_files: number;
  total_lines: number;
  total_functions: number;
  total_classes: number;
  total_methods: number;
  total_dependencies: number;
  total_calls: number;
  confirmed_edges: number;
  inferred_edges: number;
  languages: LanguageStat[];
  frameworks: string[];
  entry_points: Array<{
    node_id: string;
    name: string;
    file_path: string;
    reason: string;
  }>;
  config_files: string[];
  most_connected_modules: ConnectedModuleStat[];
  critical_components: ConnectedModuleStat[];
  recent_activity: AnalysisActivityItem[];
}

export interface FileTreeNode {
  name: string;
  path: string;
  type: "file" | "directory";
  language?: string | null;
  size: number;
  lines: number;
  symbol_count: number;
  children?: FileTreeNode[] | null;
}

export interface FileContentResponse {
  path: string;
  language: string;
  content: string;
  lines: number;
  symbols: GraphNode[];
}

export interface ExecutionStep {
  id: string;
  node_id: string;
  name: string;
  node_type: string;
  file_path: string;
  line_start: number;
  depth: number;
  inferred: boolean;
  edge_type: string;
  children: ExecutionStep[];
}

export interface ExecutionFlowEntry {
  entry_id: string;
  name: string;
  file_path: string;
  line_start: number;
  reason: string;
  confidence: "confirmed" | "inferred";
  steps: ExecutionStep[];
}

export interface ExecutionFlowResponse {
  entry_points: ExecutionFlowEntry[];
  total_flows: number;
}

export interface ImpactItem {
  node_id: string;
  name: string;
  type: string;
  file_path: string;
  line_start: number;
  impact_level: "direct" | "indirect" | "uncertain";
  distance: number;
  path: string[];
  path_labels: string[];
  reason: string;
}

export interface ImpactReport {
  target: GraphNode;
  direct_impacts: ImpactItem[];
  indirect_impacts: ImpactItem[];
  uncertain_impacts: ImpactItem[];
  total_affected: number;
  affected_files: string[];
  risk_level: "low" | "medium" | "high" | "critical";
  summary: string;
}

// ---------------------------------------------------------------------------
// SynthLM (vendored local SLM analyst). Mirrors backend/app/synthlm/router.py.
// ---------------------------------------------------------------------------

export interface SynthLmCitation {
  path: string;
  line: number;
  end?: number;
  ok: boolean;
  matched?: string;
  reason?: string;
  cmd?: string;
}

export interface SynthLmEvidence {
  id?: string;
  path: string;
  start: number;
  end: number;
  kind?: string;
  name?: string;
  score?: number;
}

export interface SynthLmStats {
  files: number;
  chunks: number;
  symbols: number;
  calls: number;
  loc: number;
  languages: Record<string, number>;
  skipped?: Record<string, number>;
  index_tokens: number;
}

export interface SynthLmCommand {
  label: string;
  cmd: string;
  why?: string;
  cwd?: string;
  confidence?: string;
  evidence?: string;
}

export interface SynthLmRunbook {
  commands: SynthLmCommand[];
}

export interface SynthLmModelStatus {
  online: boolean;
  models: string[];
  model_present: boolean;
  default_model?: string;
  model?: string;
}

export interface SynthLmPublicConfig {
  kind: string;
  base_url: string;
  model: string;
  key_set: boolean;
}

export interface SynthLmIndexState {
  project_id: string;
  indexed: boolean;
  root: string;
  stats: SynthLmStats | null;
  build_ms: number | null;
  built_at: string | null;
  commands: SynthLmRunbook | null;
  model: SynthLmModelStatus;
  llm?: SynthLmPublicConfig | null;
}

export interface SynthLmTreeFile {
  rel: string;
  loc: number;
  symbols: number;
  lang: string;
}

export interface SynthLmTree {
  root: string;
  files: SynthLmTreeFile[];
  stats: SynthLmStats;
  notes: Record<string, string>;
}

export interface SynthLmReport {
  before?: Record<string, number | string | null> | null;
  after?: Record<string, number | string | null> | null;
  before_kinds?: Record<string, Record<string, number | string | null>>;
  after_kinds?: Record<string, Record<string, number | string | null>>;
  unseen?: Record<string, unknown> | null;
  live?: Record<string, unknown> | null;
  training: Record<string, unknown>;
  model: SynthLmModelStatus;
}

export interface SynthLmHandoff {
  markdown: string;
  tokens: number;
  saved_vs_repo?: number;
  [key: string]: unknown;
}

export interface SynthLmCheck {
  citations: SynthLmCitation[];
  grounded: boolean;
  ok_count: number;
  total: number;
}

export interface SynthLmLlmModels {
  configured: SynthLmPublicConfig | null;
  ollama_models: Array<{ name: string; size_gb: number }>;
}

export interface SynthLmLlmConfigResult {
  configured: SynthLmPublicConfig | null;
  reachable: boolean;
  detail: string;
}

export interface SynthLmDiscoverResult {
  ok: boolean;
  models: string[];
  detail: string;
}

export interface SynthLmSelftestRow {
  question: string;
  intent?: string | null;
  sent_tokens?: number | null;
  grounded: boolean;
  mode?: string | null;
  citations: number;
  ms: number;
  first_line: string;
  error?: string | null;
}

export interface SynthLmSelftest {
  rows: SynthLmSelftestRow[];
  grounded: number;
  total: number;
  total_sent: number;
  repo_tokens: number | null;
  seconds: number;
}

export type SynthLmMode = "direct" | "connected";

export interface SynthLmChatRequest {
  question: string;
  budget?: number;
  briefing?: boolean;
  history?: Array<{ role: "user" | "assistant"; content: string }>;
}

/** One NDJSON event from chat / connected mode. Fields are optional because
 *  each event type carries a different subset; `type` is the discriminator. */
export interface SynthLmStreamEvent {
  type:
    | "meta"
    | "token"
    | "repairing"
    | "replace"
    | "briefing"
    | "done"
    | "error"
    | "connected"
    | "ask"
    | "slm"
    | "packet"
    | "think"
    | "final"
    | "step"
    | "brief";
  text?: string;
  answer?: string;
  message?: string;
  stage?: string;
  question?: string;
  intent?: string | null;
  mode?: string;
  grounded?: boolean;
  citations?: SynthLmCitation[];
  evidence?: SynthLmEvidence[];
  sent_tokens?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  repo_tokens?: number;
  ratio?: number | null;
  context_tokens?: number;
  map_tokens?: number;
  briefing?: boolean;
  model?: string | null;
  kind?: string | null;
  tokens?: number;
  saved_vs_repo?: number;
  skipped?: boolean;
  slm_calls?: number;
  name?: string;
  system?: string;
  prompt?: string;
}

export type SynthLmLlmKind = "ollama" | "openai" | "anthropic" | "subagent";
