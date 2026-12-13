import React, { useEffect, useState } from "react";
import {
  Activity,
  Box,
  Code2,
  FileCode2,
  GitBranch,
  Layers,
  Network,
  Sparkles,
  Zap,
} from "lucide-react";
import {
  Bar,
  BarChart,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { AnalysisSummary } from "../types/api";
import { ParticleShapeCanvas } from "./ParticleShapeCanvas";

interface OverviewViewProps {
  summary: AnalysisSummary;
  onNavigateTab: (tab: string) => void;
  onOpenFile: (path: string, line?: number) => void;
}

// Muted clavicule gradients per language (token pairs only — no off-palette hues).
const LANGUAGE_GRADIENTS: Record<string, [string, string]> = {
  Python: ["var(--cv-gold-soft)", "var(--cv-gold)"],
  JavaScript: ["var(--cv-violet-deep)", "var(--cv-violet)"],
  TypeScript: ["var(--cv-violet)", "var(--cv-info)"],
  Go: ["var(--cv-info)", "var(--cv-success)"],
  Java: ["var(--cv-orange)", "var(--cv-gold-soft)"],
  Rust: ["var(--cv-pink)", "var(--cv-orange)"],
  COBOL: ["var(--cv-gold-deep)", "var(--cv-gold-soft)"],
  C: ["var(--cv-success)", "var(--cv-info)"],
  "C++": ["var(--cv-success)", "var(--cv-violet-deep)"],
  "C#": ["var(--cv-violet-deep)", "var(--cv-pink)"],
  Ruby: ["var(--cv-danger)", "var(--cv-pink)"],
  PHP: ["var(--cv-info)", "var(--cv-violet)"],
  Swift: ["var(--cv-orange)", "var(--cv-pink)"],
  Kotlin: ["var(--cv-violet)", "var(--cv-orange)"],
  Shell: ["var(--cv-muted)", "var(--cv-subtle)"],
  Markdown: ["var(--cv-muted)", "var(--cv-gold-soft)"],
  HTML: ["var(--cv-orange)", "var(--cv-gold)"],
  CSS: ["var(--cv-info)", "var(--cv-violet-deep)"],
  SQL: ["var(--cv-success)", "var(--cv-info)"],
};
const DEFAULT_GRADIENT: [string, string] = ["var(--cv-muted)", "var(--cv-subtle)"];

/** Count-up number (ease-out cubic 900ms; instant under reduced motion). */
function AnimatedNumber({ value }: { value: number }) {
  const [display, setDisplay] = useState(0);
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setDisplay(value);
      return;
    }
    let raf = 0;
    const start = performance.now();
    const tick = (t: number) => {
      const p = Math.min(1, (t - start) / 900);
      setDisplay(Math.round(value * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);
  return <>{display.toLocaleString()}</>;
}

/** Pointer-tracked tilt + glare (CSS vars --rx/--ry/--mx/--my). */
function tiltProps() {
  return {
    onMouseMove: (event: React.MouseEvent<HTMLDivElement>) => {
      const rect = event.currentTarget.getBoundingClientRect();
      const px = (event.clientX - rect.left) / rect.width;
      const py = (event.clientY - rect.top) / rect.height;
      event.currentTarget.style.setProperty("--ry", `${((px - 0.5) * 7).toFixed(2)}deg`);
      event.currentTarget.style.setProperty("--rx", `${((0.5 - py) * 7).toFixed(2)}deg`);
      event.currentTarget.style.setProperty("--mx", `${(px * 100).toFixed(1)}%`);
      event.currentTarget.style.setProperty("--my", `${(py * 100).toFixed(1)}%`);
    },
    onMouseLeave: (event: React.MouseEvent<HTMLDivElement>) => {
      event.currentTarget.style.setProperty("--rx", "0deg");
      event.currentTarget.style.setProperty("--ry", "0deg");
    },
  };
}

function languageGradient(language: string): string {
  const [from, to] = LANGUAGE_GRADIENTS[language] ?? DEFAULT_GRADIENT;
  return `linear-gradient(90deg, ${from}, ${to})`;
}

export const OverviewView: React.FC<OverviewViewProps> = ({
  summary,
  onNavigateTab,
  onOpenFile,
}) => {
  const kpis = [
    {
      label: "Total Files",
      value: summary.total_files,
      sub: `${summary.source_files} parsed source • ${summary.total_lines.toLocaleString()} LOC`,
      icon: FileCode2,
      color: "text-clavicule-violet",
    },
    {
      label: "Functions & Methods",
      value: summary.total_functions + summary.total_methods,
      sub: `${summary.total_functions} functions • ${summary.total_methods} methods`,
      icon: Code2,
      color: "text-clavicule-success",
    },
    {
      label: "Classes",
      value: summary.total_classes,
      sub: "Object-oriented definitions",
      icon: Box,
      color: "text-clavicule-gold",
    },
    {
      label: "Dependencies",
      value: summary.total_dependencies,
      sub: `${summary.total_calls} function call edges`,
      icon: GitBranch,
      color: "text-clavicule-info",
    },
  ];

  const moduleChartData = summary.most_connected_modules.slice(0, 6).map((m) => ({
    name: m.name,
    incoming: m.in_degree,
    outgoing: m.out_degree,
    file_path: m.file_path,
  }));

  return (
    <div className="mx-auto max-w-7xl space-y-6 p-4 sm:p-6">
      {/* Header Banner */}
      <div className="relative flex flex-col overflow-hidden md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-white/[0.06]">
        <div aria-hidden="true" className="pointer-events-none absolute -right-10 top-1/2 h-48 w-72 -translate-y-1/2 opacity-50">
          <ParticleShapeCanvas shape="ring" className="h-full w-full" />
        </div>
        <div className="relative">
          <div className="flex items-center gap-2.5">
            <h2 className="text-xl font-semibold text-clavicule-ivory">{summary.project_name}</h2>
            <span className="cv-badge font-mono text-[10px] uppercase tracking-[0.08em] text-clavicule-success" role="status">
              <span className="h-1.5 w-1.5 rounded-full bg-clavicule-success" aria-hidden="true" />
              Analysis complete
            </span>
            {summary.is_demo && (
              <span className="cv-badge text-[10px] font-mono uppercase">
                Presentation Mode
              </span>
            )}
          </div>
          <p className="text-xs text-clavicule-muted mt-1">
            {summary.confirmed_edges} confirmed AST/import relationships • {summary.inferred_edges} inferred static links
          </p>
        </div>

        <div className="relative flex flex-wrap items-center gap-2">
          {summary.frameworks.map((fw) => (
            <span
              key={fw}
              className="cv-badge"
            >
              {fw}
            </span>
          ))}
          <button
            onClick={() => onNavigateTab("architecture")}
            onMouseMove={(event) => { const r = event.currentTarget.getBoundingClientRect(); event.currentTarget.style.transform = `translate(${(((event.clientX - r.left) / r.width - 0.5) * 10).toFixed(1)}px, ${(((event.clientY - r.top) / r.height - 0.5) * 8).toFixed(1)}px)`; }} onMouseLeave={(event) => { event.currentTarget.style.transform = ""; }}
            className="cv-button cv-button-primary transition-transform duration-150"
          >
            <Network className="w-3.5 h-3.5" />
            Open Architecture Graph
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map((k, i) => (
          <div
            key={k.label}
            className="cv-card v2-tilt cv-view-enter p-4 transition-colors hover:border-clavicule-gold/30"
            style={{ animationDelay: `${i * 70}ms` }}
            {...tiltProps()}
          >
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-clavicule-subtle">{k.label}</span>
              <k.icon className={`w-4 h-4 ${k.color}`} />
            </div>
            <div
              className={`mt-2 font-mono text-[28px] leading-none font-semibold ${
                i === 0 ? "text-clavicule-gold" : "text-clavicule-ivory"
              }`}
            >
              <AnimatedNumber value={k.value} />
            </div>
            <div
              className={`mt-2 font-mono text-[10px] uppercase tracking-[0.08em] ${
                i === 0 ? "text-clavicule-gold/80" : "text-clavicule-subtle"
              }`}
            >
              {k.sub}
            </div>
          </div>
        ))}
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Most Connected Modules Chart */}
        <div className="cv-card v2-glow-border lg:col-span-7 p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="v2-panel-title">Most Connected Modules</h3>
              <p className="text-xs text-clavicule-subtle">Incoming vs outgoing dependency fan-in/fan-out</p>
            </div>
            <button
              onClick={() => onNavigateTab("dependencies")}
              className="text-xs text-clavicule-violet hover:text-clavicule-gold font-mono"
            >
              View Dependency Graph →
            </button>
          </div>
          {moduleChartData.length > 0 ? (
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={moduleChartData} layout="vertical" margin={{ left: 10, right: 20 }} barCategoryGap="30%">
                  <XAxis type="number" stroke="var(--cv-subtle)" fontSize={11} />
                  <YAxis dataKey="name" type="category" stroke="var(--cv-muted)" fontSize={11} width={135} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "var(--cv-panel)",
                      border: "1px solid rgba(255,255,255,0.1)",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <defs>
                    <linearGradient id="cvFanIn" x1="0" y1="0" x2="1" y2="0">
                      <stop offset="0%" stopColor="var(--cv-violet-deep)" />
                      <stop offset="100%" stopColor="var(--cv-violet)" />
                    </linearGradient>
                    <linearGradient id="cvFanOut" x1="0" y1="0" x2="1" y2="0">
                      <stop offset="0%" stopColor="var(--cv-gold-soft)" />
                      <stop offset="100%" stopColor="var(--cv-gold)" />
                    </linearGradient>
                  </defs>
                  <Bar dataKey="incoming" name="Incoming Dependents" stackId="a" fill="url(#cvFanIn)" radius={[6, 0, 0, 6]} barSize={18} />
                  <Bar dataKey="outgoing" name="Outgoing Imports" stackId="a" fill="url(#cvFanOut)" radius={[0, 6, 6, 0]} barSize={18} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <div className="h-64 flex items-center justify-center text-xs text-clavicule-subtle">
              No inter-file dependencies detected in this repository.
            </div>
          )}
        </div>

        {/* Language Breakdown */}
        <div className="cv-card lg:col-span-5 flex flex-col justify-between p-5">
          <div>
            <h3 className="v2-panel-title">Programming Languages</h3>
            <p className="text-xs text-clavicule-subtle mb-4">Detected from repository file extensions & AST</p>

            <div className="space-y-3">
              {summary.languages.map((lang) => (
                <div key={lang.language} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-clavicule-ivory font-medium">{lang.language}</span>
                    <span className="font-mono text-clavicule-muted">
                      {lang.files} files • {lang.lines.toLocaleString()} lines ({lang.percentage}%)
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-white/[0.05] overflow-hidden">
                    <div
                      className="v2-bar-fill h-full rounded-full"
                      style={{
                        width: `${Math.max(4, lang.percentage)}%`,
                        backgroundImage: languageGradient(lang.language),
                        boxShadow: "inset 0 1px 0 rgba(243, 237, 225, 0.28), 0 2px 8px rgba(0, 0, 0, 0.3)",
                      }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {summary.config_files.length > 0 && (
            <div className="mt-5 pt-4 border-t border-white/[0.06]">
              <div className="text-[11px] font-mono uppercase tracking-wider text-clavicule-subtle mb-2">
                Configuration Files
              </div>
              <div className="flex flex-wrap gap-1.5">
                {summary.config_files.slice(0, 8).map((cf) => (
                  <button
                    key={cf}
                    onClick={() => onOpenFile(cf, 1)}
                    className="cv-button cv-button-secondary min-h-8 rounded px-2 py-1 text-[11px] font-mono"
                  >
                    {cf}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Bottom Row: Entry Points, Critical Components & Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Entry Points */}
        <div className="cv-card p-5">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Zap className="w-4 h-4 text-amber-400" />
              <h3 className="v2-panel-title">Detected Entry Points</h3>
              <span className="font-mono text-[10px] text-clavicule-subtle">
                {summary.entry_points.length} found
              </span>
            </div>
            <button
              onClick={() => onNavigateTab("execution-flow")}
              className="text-[11px] font-mono text-amber-300 hover:underline"
            >
              Trace Flow →
            </button>
          </div>
          <div className="space-y-2">
            {summary.entry_points.length > 0 ? (
              summary.entry_points.map((ep, idx) => (
                <button
                  key={ep.file_path}
                  onClick={() => onOpenFile(ep.file_path, 1)}
                  style={{ animationDelay: `${idx * 60}ms` }}
                  className="cv-panel cv-view-enter w-full rounded-lg p-2.5 text-left transition-all duration-200 hover:-translate-y-0.5 hover:border-clavicule-gold/40 hover:shadow-[0_10px_24px_rgba(0,0,0,0.35),0_0_18px_rgba(233,180,94,0.15)]"
                >
                  <div className="text-xs font-mono text-amber-200">{ep.file_path}</div>
                  <div className="text-[11px] text-clavicule-muted mt-0.5">{ep.reason}</div>
                </button>
              ))
            ) : (
              <div className="text-xs text-clavicule-subtle">No explicit entry point detected.</div>
            )}
          </div>
        </div>

        {/* Critical Components */}
        <div className="cv-card p-5">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Layers className="w-4 h-4 text-violet-400" />
              <h3 className="v2-panel-title">Critical Components</h3>
              <span className="font-mono text-[10px] text-clavicule-subtle">
                top {Math.min(5, summary.critical_components.length)}
              </span>
            </div>
            <button
              onClick={() => onNavigateTab("impact")}
              className="text-[11px] font-mono text-violet-300 hover:underline"
            >
              Simulate Impact →
            </button>
          </div>
          <div className="space-y-2">
            {summary.critical_components.slice(0, 5).map((comp, idx) => (
              <button
                key={comp.id}
                onClick={() => onOpenFile(comp.file_path, 1)}
                style={{ animationDelay: `${idx * 60}ms` }}
                className="cv-panel cv-view-enter flex w-full items-center justify-between gap-2 rounded-lg p-2.5 text-left transition-all duration-200 hover:-translate-y-0.5 hover:border-clavicule-violet/40 hover:shadow-[0_10px_24px_rgba(0,0,0,0.35)]"
              >
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-mono text-clavicule-ivory truncate">{comp.name}</div>
                  <div className="text-[11px] text-clavicule-subtle truncate">{comp.file_path}</div>
                  <div className="mt-1.5 h-1 w-full max-w-[180px] overflow-hidden rounded-full bg-white/[0.06]" aria-hidden="true">
                    <div
                      className="v2-bar-fill h-full rounded-full"
                      style={{
                        width: `${comp.in_degree + comp.out_degree > 0 ? (comp.in_degree / (comp.in_degree + comp.out_degree)) * 100 : 50}%`,
                        backgroundImage: "linear-gradient(90deg, var(--cv-violet), var(--cv-gold))",
                      }}
                    />
                  </div>
                </div>
                <span className="shrink-0 text-[10px] font-mono px-2 py-0.5 rounded bg-violet-500/15 text-violet-300">
                  {comp.in_degree} in / {comp.out_degree} out
                </span>
              </button>
            ))}
          </div>
        </div>

        {/* Recent Analysis Activity */}
        <div className="cv-card p-5">
          <div className="flex items-center gap-2 mb-3">
            <Activity className="w-4 h-4 text-emerald-400" />
            <h3 className="v2-panel-title">Analysis Pipeline Log</h3>
          </div>
          <div className="space-y-2.5">
            {summary.recent_activity.map((act, idx) => (
              <div key={idx} className="cv-view-enter flex items-start gap-2.5 text-xs" style={{ animationDelay: `${idx * 90}ms` }}>
                <Sparkles className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5 animate-pulse" style={{ animationDelay: `${idx * 0.3}s` }} />
                <div>
                  <div className="font-mono text-[11px] uppercase text-clavicule-muted">{act.step}</div>
                  <div className="text-zinc-300 text-xs">{act.detail}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
