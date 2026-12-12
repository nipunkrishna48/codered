import React, { useEffect, useRef, useState } from "react";
import {
  Box,
  BrainCircuit,
  CheckCircle2,
  CircleAlert,
  Code2,
  FolderUp,
  GitBranch,
  Home,
  LayoutDashboard,
  Loader2,
  Menu,
  Network,
  Search,
  Settings,
  ShieldAlert,
  WifiOff,
  Workflow,
  X,
  Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { api } from "../api/client";
import { useBackendConnection } from "../api/BackendConnectionProvider";
import type {
  AnalysisSummary,
  ExecutionFlowResponse,
  FileTreeNode,
  GraphData,
  Project,
} from "../types/api";
import { AiTutorView } from "./AiTutorView";
import { ExecutionFlowView } from "./ExecutionFlowView";
import { GraphCanvas } from "./GraphCanvas";
import { ImpactAnalysisView } from "./ImpactAnalysisView";
import { Logo } from "./Logo";
import { OverviewView } from "./OverviewView";
import { ProjectIntelligenceView } from "./ProjectIntelligenceView";
import { SettingsView } from "./SettingsView";
import { SourceExplorerView } from "./SourceExplorerView";
import { SynthLMView } from "./SynthLMView";

export type DashboardTab =
  | "overview"
  | "architecture"
  | "dependencies"
  | "call-graph"
  | "execution-flow"
  | "impact"
  | "project-intelligence"
  | "synthlm"
  | "ai-tutor"
  | "source"
  | "settings";

interface DashboardShellProps {
  project: Project;
  onGoHome: () => void;
  onGoUpload: () => void;
}

interface DashboardNavItem {
  id: DashboardTab | "symbol-search";
  label: string;
  icon: LucideIcon;
  tab?: DashboardTab;
  detail?: string;
}

const NAV_GROUPS: Array<{ label: string; items: DashboardNavItem[] }> = [
  {
    label: "Workspace",
    items: [
      { id: "overview", tab: "overview", label: "Overview", icon: LayoutDashboard },
      { id: "architecture", tab: "architecture", label: "Architecture", icon: Network },
      { id: "dependencies", tab: "dependencies", label: "Dependencies", icon: GitBranch },
      { id: "call-graph", tab: "call-graph", label: "Call Graph", icon: Workflow },
      { id: "execution-flow", tab: "execution-flow", label: "Execution Flow", icon: Zap },
      { id: "impact", tab: "impact", label: "Change Impact", icon: ShieldAlert },
      { id: "source", tab: "source", label: "Source Explorer", icon: Code2 },
    ],
  },
  {
    label: "Intelligence",
    items: [
      {
        id: "symbol-search",
        tab: "architecture",
        label: "Symbol Search",
        icon: Search,
        detail: "Filters the loaded graph",
      },
      {
        id: "project-intelligence",
        tab: "project-intelligence",
        label: "Project Intelligence",
        icon: Box,
        detail: "Frameworks, manifests & architecture",
      },
      {
        id: "synthlm",
        tab: "synthlm",
        label: "SynthLM",
        icon: BrainCircuit,
        detail: "Planned model integration",
      },
    ],
  },
  {
    label: "System",
    items: [{ id: "settings", tab: "settings", label: "Settings", icon: Settings }],
  },
];

export const DashboardShell: React.FC<DashboardShellProps> = ({
  project,
  onGoHome,
  onGoUpload,
}) => {
  const [activeTab, setActiveTab] = useState<DashboardTab>("overview");
  const [activeNavItem, setActiveNavItem] = useState<DashboardNavItem["id"]>("overview");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const connectionStatus = useBackendConnection();
  const [globalSearch, setGlobalSearch] = useState("");
  const globalSearchRef = useRef<HTMLInputElement>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [summary, setSummary] = useState<AnalysisSummary | null>(null);
  const [graph, setGraph] = useState<GraphData | null>(null);
  const [dependencies, setDependencies] = useState<GraphData | null>(null);
  const [callGraph, setCallGraph] = useState<GraphData | null>(null);
  const [executionFlow, setExecutionFlow] = useState<ExecutionFlowResponse | null>(null);
  const [fileTree, setFileTree] = useState<FileTreeNode[]>([]);

  const [sourceTarget, setSourceTarget] = useState<{ path: string; line?: number } | null>(null);
  const [impactTargetId, setImpactTargetId] = useState<string | null>(null);

  const navigateToTab = (
    tab: DashboardTab,
    navItem: DashboardNavItem["id"] = tab
  ) => {
    setActiveTab(tab);
    setActiveNavItem(navItem);
    setMobileNavOpen(false);
    if (
      navItem === "symbol-search" &&
      window.matchMedia("(min-width: 1024px)").matches
    ) {
      window.setTimeout(() => globalSearchRef.current?.focus(), 0);
    }
  };

  useEffect(() => {
    if (!mobileNavOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileNavOpen(false);
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileNavOpen]);

  useEffect(() => {
    setLoading(true);
    setError(null);
    Promise.all([
      api.getAnalysis(project.id),
      api.getGraph(project.id),
      api.getDependencies(project.id),
      api.getCallGraph(project.id),
      api.getExecutionFlow(project.id),
      api.getFiles(project.id),
    ])
      .then(([sum, g, deps, calls, flow, files]) => {
        setSummary(sum);
        setGraph(g);
        setDependencies(deps);
        setCallGraph(calls);
        setExecutionFlow(flow);
        setFileTree(files.tree);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load repository analysis.");
      })
      .finally(() => setLoading(false));
  }, [project.id]);

  const handleOpenSource = (filePath: string, line?: number) => {
    setSourceTarget({ path: filePath, line });
    navigateToTab("source");
  };

  const handleRunImpact = (nodeId: string) => {
    setImpactTargetId(nodeId);
    navigateToTab("impact");
  };

  return (
    <div className="cv-app flex min-h-screen overflow-x-hidden">
      {mobileNavOpen && (
        <button
          type="button"
          aria-label="Close workspace navigation"
          className="fixed inset-0 z-30 bg-black/70 backdrop-blur-[2px] md:hidden"
          onClick={() => setMobileNavOpen(false)}
        />
      )}

      {activeTab === "project-intelligence" && (
        <ProjectIntelligenceView project={project} />
      )}

      <aside
        id="workspace-navigation"
        aria-label="Workspace navigation"
        className={`fixed inset-y-0 left-0 z-40 flex h-screen w-72 max-w-[86vw] shrink-0 flex-col border-r border-clavicule-line/70 bg-clavicule-obsidian/95 shadow-cv-panel transition-transform duration-300 md:sticky md:top-0 md:z-10 md:w-[17rem] md:max-w-none md:translate-x-0 ${
          mobileNavOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex min-h-[4.5rem] items-center justify-between border-b border-clavicule-line/60 px-5">
          <button
            type="button"
            onClick={onGoHome}
            className="rounded-md text-left"
            aria-label="Go to Clavicule home"
          >
            <Logo size="sm" />
          </button>
          <button
            type="button"
            onClick={() => setMobileNavOpen(false)}
            className="cv-icon-button md:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="border-b border-clavicule-line/60 p-4">
          <div className="cv-panel p-3.5">
            <div className="cv-kicker text-[9px]">Active repository</div>
            <div className="mt-2 truncate text-sm font-medium text-clavicule-ivory" title={project.name}>
              {project.name}
            </div>
            <div className="mt-1 truncate font-mono text-[10px] text-clavicule-subtle" title={project.id}>
              {project.id}
            </div>
            <button
              type="button"
              onClick={onGoUpload}
              className="cv-button cv-button-secondary mt-4 min-h-9 w-full py-1.5 text-[11px]"
            >
              <FolderUp className="h-3.5 w-3.5 text-clavicule-gold" />
              Switch or import repository
            </button>
          </div>
        </div>

        <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5" aria-label="Workspace sections">
          {NAV_GROUPS.map((group) => (
            <div key={group.label}>
              <h2 className="mb-2 px-3 font-mono text-[9px] font-medium uppercase tracking-[0.18em] text-clavicule-subtle">
                {group.label}
              </h2>
              <div className="space-y-1">
                {group.items.map((item) => {
                  const active = activeNavItem === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => item.tab && navigateToTab(item.tab, item.id)}
                      aria-current={active ? "page" : undefined}
                      aria-label={item.id === "symbol-search" ? "Symbol Search; filters the loaded graph" : item.label}
                      title={item.id === "symbol-search" ? "Filters the currently loaded graph; this is not ranked project-wide search." : undefined}
                      className={`flex w-full items-start gap-3 rounded-lg border-l-2 px-3 py-2.5 text-left text-xs transition-colors ${
                        active
                          ? "border-clavicule-gold bg-clavicule-panel text-clavicule-ivory"
                          : "border-transparent text-clavicule-muted hover:bg-clavicule-panel/70 hover:text-clavicule-ivory"
                      }`}
                    >
                      <item.icon
                        className={`mt-0.5 h-4 w-4 shrink-0 ${active ? "text-clavicule-gold" : "text-clavicule-subtle"}`}
                        strokeWidth={1.7}
                      />
                      <span className="min-w-0 flex-1">
                        <span className="block">{item.label}</span>
                        {item.detail && (
                          <span className="mt-1 block text-[9px] leading-4 text-clavicule-subtle">
                            {item.detail}
                          </span>
                        )}
                      </span>
                      {active && <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-clavicule-gold" />}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        <div className="border-t border-clavicule-line/60 p-3">
          <button
            type="button"
            onClick={() => {
              setMobileNavOpen(false);
              onGoHome();
            }}
            className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-xs text-clavicule-muted transition-colors hover:bg-clavicule-panel hover:text-clavicule-ivory"
          >
            <Home className="h-3.5 w-3.5" />
            <span>Landing page</span>
          </button>
        </div>
      </aside>

      <div className="flex min-h-screen min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex min-h-[4.5rem] shrink-0 items-center justify-between gap-3 border-b border-clavicule-line/70 bg-clavicule-obsidian/90 px-4 backdrop-blur-md sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="cv-icon-button md:hidden"
              aria-label="Open workspace navigation"
              aria-expanded={mobileNavOpen}
              aria-controls="workspace-navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <div className="cv-kicker truncate text-[9px]">Workspace / {activeTab.replace("-", " ")}</div>
              <h1 className="truncate text-sm font-semibold text-clavicule-ivory sm:text-base">
                {project.name}
              </h1>
            </div>
            <div className="hidden items-center gap-1.5 lg:flex">
              {summary?.languages.slice(0, 3).map((language) => (
                <span key={language.language} className="cv-badge text-[9px]">
                  {language.language}
                </span>
              ))}
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2 sm:gap-3">
            <div className="relative hidden lg:block">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-clavicule-subtle" />
              <input
                ref={globalSearchRef}
                type="search"
                value={globalSearch}
                aria-label="Filter symbols in the loaded graph"
                onChange={(event) => {
                  setGlobalSearch(event.target.value);
                  if (activeTab === "overview" && event.target.value.trim()) {
                    navigateToTab("architecture");
                  }
                }}
                placeholder="Filter loaded graph..."
                className="cv-input min-h-10 w-48 pl-9 pr-3 text-xs xl:w-60"
              />
            </div>

            <span
              role="status"
              aria-live="polite"
              className={`cv-badge cv-status-${connectionStatus}`}
            >
              {connectionStatus === "connected" ? (
                <CheckCircle2 className="w-3 h-3" />
              ) : connectionStatus === "connecting" ? (
                <Loader2 className="w-3 h-3 animate-spin" />
              ) : connectionStatus === "disconnected" ? (
                <WifiOff className="w-3 h-3" />
              ) : (
                <CircleAlert className="w-3 h-3" />
              )}
              {connectionStatus.charAt(0).toUpperCase() + connectionStatus.slice(1)}
            </span>

            <span className="hidden font-mono text-[9px] uppercase tracking-wider text-clavicule-subtle sm:inline">
              Project {project.status}
            </span>
          </div>
        </header>

        {/* Main Content */}
        <main className="min-w-0 flex-1 overflow-y-auto">
          {loading ? (
            <div className="cv-loading-state mx-auto mt-12 max-w-lg flex-col">
              <Loader2 className="h-6 w-6 animate-spin text-clavicule-gold" />
              <span className="text-xs">Loading repository analysis...</span>
            </div>
          ) : error ? (
            <div className="mx-auto max-w-xl p-5 sm:p-8">
              <div role="alert" className="cv-error-state text-sm">
                {error}
              </div>
            </div>
          ) : (
            <>
              {activeTab === "overview" && summary && (
                <OverviewView
                  summary={summary}
                  onNavigateTab={(tab) => navigateToTab(tab as DashboardTab)}
                  onOpenFile={handleOpenSource}
                />
              )}

              {activeTab === "architecture" && graph && (
                <GraphCanvas
                  title="Interactive Software Architecture Graph"
                  subtitle="Full topology across modules, files, classes, functions and methods."
                  graphData={graph}
                  mode="architecture"
                  onOpenSource={handleOpenSource}
                  onRunImpact={handleRunImpact}
                  externalSearch={globalSearch}
                />
              )}

              {activeTab === "dependencies" && dependencies && (
                <GraphCanvas
                  title="Module & File Dependency Graph"
                  subtitle="Inspect import fan-in/fan-out. Click any node and choose 'Isolate Node' to focus on its upstream & downstream links."
                  graphData={dependencies}
                  mode="dependencies"
                  onOpenSource={handleOpenSource}
                  onRunImpact={handleRunImpact}
                  externalSearch={globalSearch}
                />
              )}

              {activeTab === "call-graph" && callGraph && (
                <GraphCanvas
                  title="Function-Level Call Graph"
                  subtitle="Caller-to-callee invocation chains extracted via AST & Tree-sitter. Dashed lines mark statically inferred calls."
                  graphData={callGraph}
                  mode="call-graph"
                  onOpenSource={handleOpenSource}
                  onRunImpact={handleRunImpact}
                  externalSearch={globalSearch}
                />
              )}

              {activeTab === "execution-flow" && executionFlow && (
                <ExecutionFlowView data={executionFlow} onOpenFile={handleOpenSource} />
              )}

              {activeTab === "impact" && graph && (
                <ImpactAnalysisView
                  projectId={project.id}
                  graphData={graph}
                  initialNodeId={impactTargetId}
                  onOpenSource={handleOpenSource}
                />
              )}

              {activeTab === "synthlm" && (
                <SynthLMView onOpenAiTutor={() => navigateToTab("ai-tutor")} />
              )}

              {activeTab === "ai-tutor" && (
                <AiTutorView
                  projectId={project.id}
                  projectName={project.name}
                  onOpenSource={handleOpenSource}
                />
              )}

              {activeTab === "source" && (
                <SourceExplorerView
                  projectId={project.id}
                  fileTree={fileTree}
                  targetFile={sourceTarget?.path}
                  targetLine={sourceTarget?.line}
                />
              )}

              {activeTab === "settings" && summary && (
                <SettingsView
                  project={project}
                  summary={summary}
                  onSwitchProject={onGoUpload}
                />
              )}
            </>
          )}
        </main>
      </div>
    </div>
  );
};
