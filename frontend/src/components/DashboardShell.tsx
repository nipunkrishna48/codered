import React, { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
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
  RotateCcw,
  Search,
  Settings,
  ShieldAlert,
  WifiOff,
  Workflow,
  X,
  Zap,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useBackendConnection } from "../api/BackendConnectionProvider";
import type {
  AnalysisSummary,
  ExecutionFlowResponse,
  FileTreeNode,
  GraphData,
  Project,
} from "../types/api";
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
  | "source"
  | "settings";

interface DashboardShellProps {
  project: Project;
  onGoHome: () => void;
  onGoUpload: () => void;
  onGoBack?: () => void;
  previousScreenLabel?: string;
  /** Hosted/serverless instances keep state in memory: a project can vanish. */
  onRetryDemo?: () => void;
}

interface NavEntry {
  tab: DashboardTab;
  navItem: DashboardNavItem["id"];
  label: string;
  scrollTop: number;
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
        detail: "Local SLM analyst · citations",
      },
    ],
  },
  {
    label: "System",
    items: [{ id: "settings", tab: "settings", label: "Settings", icon: Settings }],
  },
];

const NAV_LABELS: Record<string, string> = Object.fromEntries(
  NAV_GROUPS.flatMap((group) => group.items.map((item) => [item.id, item.label]))
);
NAV_LABELS["synthlm"] = "SynthLM";

const entryFor = (
  tab: DashboardTab,
  navItem: DashboardNavItem["id"],
  scrollTop = 0
): NavEntry => ({
  tab,
  navItem,
  label: NAV_LABELS[navItem] ?? tab,
  scrollTop,
});

export const DashboardShell: React.FC<DashboardShellProps> = ({
  project,
  onGoHome,
  onGoUpload,
  onGoBack,
  previousScreenLabel,
  onRetryDemo,
}) => {
  const [activeTab, setActiveTab] = useState<DashboardTab>("overview");
  const [activeNavItem, setActiveNavItem] = useState<DashboardNavItem["id"]>("overview");
  const [navHistory, setNavHistory] = useState<NavEntry[]>([
    entryFor("overview", "overview"),
  ]);
  const [navIndex, setNavIndex] = useState(0);
  const mainRef = useRef<HTMLElement | null>(null);
  const [synthlmMounted, setSynthlmMounted] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const connectionStatus = useBackendConnection();
  const [globalSearch, setGlobalSearch] = useState("");
  const globalSearchRef = useRef<HTMLInputElement>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [projectMissing, setProjectMissing] = useState(false);
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    // Keep the analyst mounted after the first visit so its conversation
    // survives opening a citation in Source Explorer.
    if (activeTab === "synthlm") setSynthlmMounted(true);
  }, [activeTab]);

  const [summary, setSummary] = useState<AnalysisSummary | null>(null);
  const [graph, setGraph] = useState<GraphData | null>(null);
  const [dependencies, setDependencies] = useState<GraphData | null>(null);
  const [callGraph, setCallGraph] = useState<GraphData | null>(null);
  const [executionFlow, setExecutionFlow] = useState<ExecutionFlowResponse | null>(null);
  const [fileTree, setFileTree] = useState<FileTreeNode[]>([]);

  const [sourceTarget, setSourceTarget] = useState<{ path: string; line?: number } | null>(null);
  const [impactTargetId, setImpactTargetId] = useState<string | null>(null);

  const restoreScroll = (scrollTop: number) => {
    window.requestAnimationFrame(() => {
      // The window is the scroller in this layout; main can scroll in other cases.
      window.scrollTo(0, scrollTop);
      if (mainRef.current) mainRef.current.scrollTop = scrollTop;
    });
  };

  const applyEntry = (entry: NavEntry) => {
    setActiveTab(entry.tab);
    setActiveNavItem(entry.navItem);
    setMobileNavOpen(false);
    restoreScroll(entry.scrollTop);
  };

  const withCurrentScroll = (entries: NavEntry[], index: number): NavEntry[] => {
    const currentScroll = Math.max(
      window.scrollY,
      mainRef.current?.scrollTop ?? 0
    );
    return entries.map((entry, i) =>
      i === index ? { ...entry, scrollTop: currentScroll } : entry
    );
  };

  const navigateToTab = (
    tab: DashboardTab,
    navItem: DashboardNavItem["id"] = tab
  ) => {
    setMobileNavOpen(false);
    const current = navHistory[navIndex];
    if (current && current.tab === tab && current.navItem === navItem) return;

    const nextHistory = [
      ...withCurrentScroll(navHistory, navIndex).slice(0, navIndex + 1),
      entryFor(tab, navItem),
    ];
    setNavHistory(nextHistory);
    setNavIndex(nextHistory.length - 1);
    applyEntry(nextHistory[nextHistory.length - 1]);

    if (
      navItem === "symbol-search" &&
      window.matchMedia("(min-width: 1024px)").matches
    ) {
      window.setTimeout(() => globalSearchRef.current?.focus(), 0);
    }
  };

  const goBack = () => {
    if (navIndex > 0) {
      const updated = withCurrentScroll(navHistory, navIndex);
      const target = updated[navIndex - 1];
      setNavHistory(updated);
      setNavIndex(navIndex - 1);
      applyEntry(target);
    } else {
      onGoBack?.();
    }
  };

  const goForward = () => {
    if (navIndex >= navHistory.length - 1) return;
    const updated = withCurrentScroll(navHistory, navIndex);
    const target = updated[navIndex + 1];
    setNavHistory(updated);
    setNavIndex(navIndex + 1);
    applyEntry(target);
  };

  const canGoBack = navIndex > 0 || Boolean(onGoBack);
  const canGoForward = navIndex < navHistory.length - 1;
  const backLabel =
    navIndex > 0 ? navHistory[navIndex - 1].label : previousScreenLabel;
  const forwardLabel =
    navIndex < navHistory.length - 1 ? navHistory[navIndex + 1].label : undefined;
  const currentLabel =
    NAV_LABELS[activeNavItem] ?? activeTab.replace("-", " ");

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "/" && !event.altKey && !event.ctrlKey && !event.metaKey) {
        const target = event.target as HTMLElement | null;
        if (!target?.closest("input, textarea, select, [contenteditable='true']")) {
          event.preventDefault();
          globalSearchRef.current?.focus();
        }
        return;
      }
      if (!event.altKey || (event.key !== "ArrowLeft" && event.key !== "ArrowRight")) return;
      const target = event.target as HTMLElement | null;
      if (
        target?.closest("input, textarea, select, [contenteditable='true']")
      ) {
        return;
      }
      event.preventDefault();
      if (event.key === "ArrowLeft" && canGoBack) goBack();
      if (event.key === "ArrowRight" && canGoForward) goForward();
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [canGoBack, canGoForward, navHistory, navIndex, onGoBack]);

  useEffect(() => {
    if (!mobileNavOpen) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMobileNavOpen(false);
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileNavOpen]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setProjectMissing(false);
    setNavHistory([entryFor("overview", "overview")]);
    setNavIndex(0);
    const load = async (attempt: number): Promise<void> => {
      try {
        const [sum, g, deps, calls, flow, files] = await Promise.all([
          api.getAnalysis(project.id),
          api.getGraph(project.id),
          api.getDependencies(project.id),
          api.getCallGraph(project.id),
          api.getExecutionFlow(project.id),
          api.getFiles(project.id),
        ]);
        if (cancelled) return;
        setSummary(sum);
        setGraph(g);
        setDependencies(deps);
        setCallGraph(calls);
        setExecutionFlow(flow);
        setFileTree(files.tree);
        setLoading(false);
      } catch (err) {
        if (cancelled) return;
        // Hosted snapshots can take a moment to become visible everywhere;
        // a 404 right after creation is often propagation, not loss.
        if (err instanceof ApiError && err.status === 404 && attempt < 2) {
          await new Promise((resolve) => setTimeout(resolve, 1500 * (attempt + 1)));
          if (!cancelled) return load(attempt + 1);
          return;
        }
        setProjectMissing(err instanceof ApiError && err.status === 404);
        setError(err instanceof Error ? err.message : "Failed to load repository analysis.");
        setLoading(false);
      }
    };
    void load(0);
    return () => {
      cancelled = true;
    };
  }, [project.id, reloadToken]);

  const handleOpenSource = (filePath: string, line?: number) => {
    setSourceTarget({ path: filePath, line });
    navigateToTab("source");
  };

  const handleRunImpact = (nodeId: string) => {
    setImpactTargetId(nodeId);
    navigateToTab("impact");
  };

  // Cursor halo: lerped follow via CSS vars (skipped for reduced motion / coarse pointers).
  const glowRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = glowRef.current;
    if (!el) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce), (pointer: coarse)").matches) {
      el.style.display = "none";
      return;
    }
    let raf = 0;
    let tx = window.innerWidth / 2;
    let ty = window.innerHeight / 3;
    let x = tx;
    let y = ty;
    const onMove = (event: PointerEvent) => {
      tx = event.clientX;
      ty = event.clientY;
    };
    const loop = () => {
      x += (tx - x) * 0.08;
      y += (ty - y) * 0.08;
      el.style.transform = `translate3d(${x}px, ${y}px, 0)`;
      raf = requestAnimationFrame(loop);
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    raf = requestAnimationFrame(loop);
    return () => {
      window.removeEventListener("pointermove", onMove);
      cancelAnimationFrame(raf);
    };
  }, []);

  return (
    <div className="cv-app cv-interior relative flex min-h-screen overflow-x-hidden">
      {/* Spatial depth layer: faint palette glows the glass panels refract. */}
      <div aria-hidden="true" className="pointer-events-none fixed inset-0 z-0 overflow-hidden">
        <div className="absolute -top-40 right-[8%] h-[30rem] w-[30rem] rounded-full bg-clavicule-violetDeep/[0.16] blur-[120px]" />
        <div className="absolute bottom-[-10rem] left-[22%] h-[24rem] w-[24rem] rounded-full bg-clavicule-gold/[0.09] blur-[120px]" />
        <div className="v2-aurora" />
      </div>
      <div ref={glowRef} aria-hidden="true" className="v2-cursor-glow" />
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
        className={`fixed inset-y-0 left-0 z-40 flex h-screen w-72 max-w-[86vw] shrink-0 flex-col border-r border-clavicule-line/70 bg-clavicule-obsidian/60 shadow-[inset_-1px_0_0_rgba(243,237,225,0.05)] backdrop-blur-xl transition-transform duration-300 md:sticky md:top-0 md:z-10 md:w-[17rem] md:max-w-none md:translate-x-0 ${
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
                {group.items.map((item, idx) => {
                  const active = activeNavItem === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => item.tab && navigateToTab(item.tab, item.id)}
                      style={{ animationDelay: `${idx * 45}ms` }}
                      aria-current={active ? "page" : undefined}
                      aria-label={item.id === "symbol-search" ? "Symbol Search; filters the loaded graph" : item.label}
                      title={item.id === "symbol-search" ? "Filters the currently loaded graph; this is not ranked project-wide search." : undefined}
                      className={`cv-view-enter flex w-full items-start gap-3 rounded-lg border-l-2 px-3 py-2.5 text-left text-xs backdrop-blur-md transition-colors ${
                        active
                          ? "border-clavicule-gold bg-clavicule-gold/10 text-clavicule-ivory shadow-[inset_0_1px_0_rgba(243,237,225,0.16),0_6px_18px_rgba(0,0,0,0.3)]"
                          : "border-transparent bg-white/[0.03] text-clavicule-muted shadow-[inset_0_1px_0_rgba(243,237,225,0.07)] hover:bg-white/[0.06] hover:text-clavicule-ivory"
                      }`}
                    >
                      <span className="mt-0.5 font-mono text-[9px] text-clavicule-subtle/70">
                        {String(idx + 1).padStart(2, "0")}
                      </span>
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
                      {active && <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-clavicule-gold animate-pulse" />}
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

      <div className="relative z-10 flex min-h-screen min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex min-h-[4.5rem] shrink-0 items-center justify-between gap-3 border-b border-clavicule-line/70 bg-clavicule-obsidian/55 px-4 shadow-[inset_0_-1px_0_rgba(243,237,225,0.04)] backdrop-blur-xl sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex shrink-0 items-center gap-1.5">
              <button
                type="button"
                onClick={goBack}
                disabled={!canGoBack}
                className="cv-icon-button disabled:cursor-not-allowed disabled:opacity-40"
                aria-label={backLabel ? `Go back to ${backLabel}` : "Go back"}
                title={
                  backLabel ? `Back to ${backLabel} (Alt+←)` : "No previous page"
                }
              >
                <ArrowLeft className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={goForward}
                disabled={!canGoForward}
                className="cv-icon-button disabled:cursor-not-allowed disabled:opacity-40"
                aria-label={forwardLabel ? `Go forward to ${forwardLabel}` : "Go forward"}
                title={
                  forwardLabel
                    ? `Forward to ${forwardLabel} (Alt+→)`
                    : "No next page"
                }
              >
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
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
              <nav aria-label="Breadcrumb" className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => navigateToTab("overview")}
                  disabled={activeTab === "overview"}
                  className="cv-kicker text-[9px] underline-offset-2 hover:underline disabled:no-underline"
                >
                  Workspace
                </button>
                <span aria-hidden="true" className="text-[9px] text-clavicule-subtle">
                  /
                </span>
                <span
                  aria-current="page"
                  className="truncate font-mono text-[9px] uppercase tracking-[0.18em] text-clavicule-ivory"
                >
                  {currentLabel}
                </span>
              </nav>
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
                placeholder="Filter loaded graph…  ( / )"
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

            <span className="hidden items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.14em] text-clavicule-muted sm:inline-flex">
              <span className="h-1.5 w-1.5 rounded-full bg-clavicule-gold" aria-hidden="true" />
              {project.source_type} · {project.status}
            </span>
          </div>
        </header>

        {/* Main Content */}
        <main ref={mainRef} className="min-w-0 flex-1 overflow-y-auto">
          {loading ? (
            <div className="cv-loading-state mx-auto mt-12 max-w-lg flex-col">
              <Loader2 className="h-6 w-6 animate-spin text-clavicule-gold" />
              <span className="text-xs">Loading repository analysis...</span>
            </div>
          ) : error ? (
            <div className="mx-auto max-w-xl p-5 sm:p-8">
              <div role="alert" className="cv-error-state text-sm">
                <p className="font-semibold">{error}</p>
                {projectMissing ? (
                  <p className="mt-2 text-xs leading-relaxed text-clavicule-muted">
                    The hosted backend runs in short-lived instances, so this project may
                    no longer exist on the instance that received the request. Reloading
                    can reach an instance that still has it. If this is the presentation
                    demo, you can also create a fresh copy.
                  </p>
                ) : (
                  <p className="mt-2 text-xs leading-relaxed text-clavicule-muted">
                    The analysis service did not answer cleanly. Reloading the analysis
                    is safe: it only reads the saved project.
                  </p>
                )}
                <div className="mt-4 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setReloadToken((token) => token + 1)}
                    className="cv-button cv-button-primary inline-flex min-h-9 items-center gap-2 px-3 py-1.5 text-xs"
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    Reload analysis
                  </button>
                  {projectMissing && (project.is_demo || project.source_type === "demo") && onRetryDemo ? (
                    <button
                      type="button"
                      onClick={onRetryDemo}
                      className="cv-button cv-button-secondary inline-flex min-h-9 items-center gap-2 px-3 py-1.5 text-xs"
                    >
                      <FolderUp className="h-3.5 w-3.5" aria-hidden="true" />
                      Load fresh presentation demo
                    </button>
                  ) : null}
                  <button
                    type="button"
                    onClick={onGoUpload}
                    className="cv-button cv-button-secondary inline-flex min-h-9 items-center gap-2 px-3 py-1.5 text-xs"
                  >
                    <FolderUp className="h-3.5 w-3.5" aria-hidden="true" />
                    Import another repository
                  </button>
                  <button
                    type="button"
                    onClick={onGoHome}
                    className="cv-button cv-button-secondary inline-flex min-h-9 items-center gap-2 px-3 py-1.5 text-xs"
                  >
                    <Home className="h-3.5 w-3.5" aria-hidden="true" />
                    Back to landing page
                  </button>
                </div>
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

              {synthlmMounted && (
                <div className={activeTab === "synthlm" ? undefined : "hidden"}>
                  <SynthLMView
                    projectId={project.id}
                    projectName={project.name}
                    projectSourceType={project.source_type}
                    projectSourceUrl={project.source_url}
                    onOpenSource={handleOpenSource}
                    onImportRepository={onGoUpload}
                  />
                </div>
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
