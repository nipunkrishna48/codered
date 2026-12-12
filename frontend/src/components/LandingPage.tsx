import React from "react";
import { motion } from "framer-motion";
import {
  ArrowDown,
  ArrowRight,
  Bot,
  Braces,
  Code2,
  FileCode2,
  GitBranch,
  Layers3,
  Network,
  Play,
  Search,
  ShieldCheck,
  Upload,
  Workflow,
  Zap,
} from "lucide-react";
import { Logo } from "./Logo";

interface LandingPageProps {
  onExploreClick: () => void;
  onTryDemo: () => void;
  isLoadingDemo: boolean;
}

const ENGINES = [
  {
    number: "01",
    title: "Source Intelligence",
    icon: FileCode2,
    description:
      "Extract definitions, imports, calls and source locations without executing repository code.",
    tone: "gold",
  },
  {
    number: "02",
    title: "Project Intelligence",
    icon: Braces,
    description:
      "Read project manifests and framework signals, then inspect confidence-backed evidence and architecture findings in the workspace.",
    tone: "violet",
  },
  {
    number: "03",
    title: "Graph Intelligence",
    icon: Network,
    description:
      "Connect code relationships into navigable architecture, dependency, call and impact views.",
    tone: "gold",
  },
];

const CAPABILITIES = [
  {
    icon: Network,
    title: "Architecture & dependencies",
    description:
      "Explore the returned graph, filter relationship types, isolate a node and follow its connections.",
  },
  {
    icon: Workflow,
    title: "Call graph & execution flow",
    description:
      "Trace statically detected callers and entry-point flows, with inferred relationships kept visible.",
  },
  {
    icon: Code2,
    title: "Read-only source explorer",
    description:
      "Open analyzed files at their referenced lines. Source remains read-only throughout the workspace.",
  },
  {
    icon: GitBranch,
    title: "Change impact",
    description:
      "Inspect the existing impact report to see confirmed and uncertain downstream relationships.",
  },
  {
    icon: Search,
    title: "Graph-local symbol filtering",
    description:
      "Filter symbols in the currently loaded graph by name, label or file path.",
  },
  {
    icon: Bot,
    title: "Codebase tutor",
    description:
      "Ask repository questions and review the returned citations, facts and static-analysis notes.",
  },
];

const STEPS = [
  {
    number: "01",
    title: "Choose a repository",
    description: "Upload a ZIP archive or import a public GitHub repository.",
    icon: Upload,
  },
  {
    number: "02",
    title: "Build a source-backed map",
    description: "Static analysis extracts code facts and relationships from the selected project.",
    icon: Layers3,
  },
  {
    number: "03",
    title: "Explore what connects",
    description: "Move from graph relationships to source, flow and impact views.",
    icon: Zap,
  },
];

const ILLUSTRATION_NODES = [
  { x: 100, y: 120, label: "SOURCE", color: "var(--cv-gold)" },
  { x: 310, y: 74, label: "CALLS", color: "var(--cv-violet)" },
  { x: 310, y: 168, label: "FLOW", color: "var(--cv-gold)" },
  { x: 520, y: 120, label: "IMPACT", color: "var(--cv-violet)" },
];

export const LandingPage: React.FC<LandingPageProps> = ({
  onExploreClick,
  onTryDemo,
  isLoadingDemo,
}) => (
  <div id="top" className="cv-app relative isolate min-h-screen overflow-hidden">
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <div className="cv-ambient-grid absolute inset-x-0 top-0 h-[40rem] opacity-60" />
      <div className="absolute -top-64 left-[15%] h-[34rem] w-[34rem] rounded-full bg-clavicule-violetDeep/10 blur-[130px]" />
      <div className="absolute right-[-14rem] top-[25rem] h-[30rem] w-[30rem] rounded-full bg-clavicule-gold/5 blur-[130px]" />
    </div>

    <header className="relative z-20 border-b border-clavicule-line/70 bg-clavicule-void/85">
      <div className="mx-auto flex min-h-[4.5rem] max-w-7xl items-center justify-between gap-4 px-5 sm:px-8">
        <a href="#top" aria-label="Clavicule home" className="rounded-md">
          <Logo size="md" />
        </a>
        <nav aria-label="Main navigation" className="hidden items-center gap-8 md:flex">
          <a className="text-xs text-clavicule-muted transition-colors hover:text-clavicule-ivory" href="#engines">
            Intelligence
          </a>
          <a className="text-xs text-clavicule-muted transition-colors hover:text-clavicule-ivory" href="#capabilities">
            Capabilities
          </a>
          <a className="text-xs text-clavicule-muted transition-colors hover:text-clavicule-ivory" href="#method">
            How it works
          </a>
        </nav>
        <div className="flex items-center gap-2 sm:gap-3">
          <button
            type="button"
            onClick={onTryDemo}
            disabled={isLoadingDemo}
            className="cv-button cv-button-secondary min-h-10 px-3 text-[11px] sm:px-4 sm:text-xs"
          >
            <Play className="h-3.5 w-3.5 text-clavicule-gold" />
            <span className="hidden sm:inline">{isLoadingDemo ? "Opening demo..." : "Try demo project"}</span>
            <span className="sm:hidden">{isLoadingDemo ? "Loading" : "Demo"}</span>
          </button>
          <button
            type="button"
            onClick={onExploreClick}
            className="cv-button cv-button-primary min-h-10 px-3 text-[11px] sm:px-4 sm:text-xs"
          >
            <span>Explore your codebase</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </header>

    <main>
      <section className="relative mx-auto grid max-w-7xl items-center gap-14 px-5 pb-20 pt-16 sm:px-8 sm:pt-24 lg:grid-cols-[0.94fr_1.06fr] lg:gap-12 lg:pb-28 lg:pt-24">
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.55, ease: "easeOut" }}
          className="relative z-10 max-w-2xl"
        >
          <div className="cv-badge mb-7">
            <ShieldCheck className="h-3.5 w-3.5" />
            <span>READ-ONLY CODE INTELLIGENCE</span>
          </div>
          <div className="cv-kicker mb-3">CLAVICULE</div>
          <h1 className="cv-display max-w-[12ch] text-[clamp(3.35rem,7vw,6.15rem)] leading-[0.93]">
            See the whole codebase.
          </h1>
          <p className="mt-6 max-w-xl text-sm leading-7 text-clavicule-muted sm:text-base sm:leading-8">
            Turn an unfamiliar repository into an interactive map of source, architecture,
            dependencies, execution flow and change impact.
          </p>
          <p className="mt-4 max-w-lg border-l border-clavicule-gold/40 pl-4 text-xs leading-6 text-clavicule-subtle sm:text-sm">
            A read-only map of source, calls, flow and impact — extracted, interpreted and
            graphed from one upload.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-3">
            <button type="button" onClick={onExploreClick} className="cv-button cv-button-primary">
              <Upload className="h-4 w-4" />
              Explore your codebase
              <ArrowRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={onTryDemo}
              disabled={isLoadingDemo}
              className="cv-button cv-button-secondary"
            >
              <Play className="h-4 w-4 text-clavicule-gold" />
              {isLoadingDemo ? "Opening demo..." : "Try demo project"}
            </button>
          </div>
          <a
            href="#method"
            className="mt-9 inline-flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.14em] text-clavicule-subtle transition-colors hover:text-clavicule-gold"
          >
            Discover the method
            <ArrowDown className="h-3.5 w-3.5" />
          </a>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, delay: 0.08, ease: "easeOut" }}
          className="relative"
        >
          <div className="absolute -inset-8 rounded-full bg-clavicule-violetDeep/10 blur-3xl" aria-hidden="true" />
          <div className="cv-card relative overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-clavicule-line/70 px-4 py-3 sm:px-5">
              <div>
                <div className="font-mono text-[10px] uppercase tracking-[0.16em] text-clavicule-muted">
                  System map
                </div>
                <div className="mt-1 text-[11px] text-clavicule-subtle">A connected view of a repository</div>
              </div>
              <span className="cv-badge text-[9px]">ILLUSTRATION · NO REPOSITORY DATA</span>
            </div>
            <div className="relative p-3 sm:p-5">
              <svg
                viewBox="0 0 620 250"
                role="img"
                aria-label="Illustration of source, calls, flow and impact connected as a codebase map. It contains no repository data."
                className="h-auto w-full"
              >
                <defs>
                  <pattern id="clavicule-grid" width="24" height="24" patternUnits="userSpaceOnUse">
                    <circle cx="1" cy="1" r="0.8" fill="rgba(243,237,225,0.12)" />
                  </pattern>
                  <linearGradient id="clavicule-edge" x1="0" x2="1">
                    <stop offset="0%" stopColor="var(--cv-gold)" stopOpacity=".22" />
                    <stop offset="52%" stopColor="var(--cv-violet)" stopOpacity=".72" />
                    <stop offset="100%" stopColor="var(--cv-gold)" stopOpacity=".26" />
                  </linearGradient>
                </defs>
                <rect width="620" height="250" rx="12" fill="url(#clavicule-grid)" />
                <path d="M170 125C220 125 225 79 265 79M170 125C220 125 225 171 265 171M365 79C410 79 415 125 450 125M365 171C410 171 415 125 450 125" stroke="url(#clavicule-edge)" strokeWidth="1.5" fill="none" />
                <path d="M170 125H450" stroke="rgba(233,180,94,.12)" strokeWidth="1" strokeDasharray="3 7" />
                {ILLUSTRATION_NODES.map((node) => (
                  <g key={node.label} transform={`translate(${node.x}, ${node.y})`}>
                    <circle r="35" fill={node.color} opacity=".06" />
                    <rect
                      x="-48"
                      y="-21"
                      width="96"
                      height="42"
                      rx="7"
                      fill="rgba(17,16,24,.96)"
                      stroke={node.color}
                      strokeOpacity=".58"
                    />
                    <circle cx="-34" cy="0" r="3" fill={node.color} />
                    <text
                      x="5"
                      y="4"
                      textAnchor="middle"
                      fill="var(--cv-ivory)"
                      fontSize="9"
                      fontFamily="JetBrains Mono, monospace"
                      letterSpacing="1.2"
                    >
                      {node.label}
                    </text>
                  </g>
                ))}
                <circle cx="218" cy="112" r="2" fill="var(--cv-gold)">
                  <animate attributeName="opacity" values=".25;1;.25" dur="3.2s" repeatCount="indefinite" />
                </circle>
                <circle cx="404" cy="143" r="2" fill="var(--cv-violet)">
                  <animate attributeName="opacity" values=".2;.9;.2" dur="4s" repeatCount="indefinite" />
                </circle>
              </svg>
              <div className="mt-2 flex flex-wrap items-center justify-between gap-3 border-t border-clavicule-line/60 pt-3">
                <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-clavicule-subtle">
                  SOURCE <span className="text-clavicule-gold">/</span> CALLS{" "}
                  <span className="text-clavicule-gold">/</span> FLOW{" "}
                  <span className="text-clavicule-gold">/</span> IMPACT
                </span>
                <span className="font-mono text-[9px] text-clavicule-subtle">READ-ONLY BY DESIGN</span>
              </div>
            </div>
          </div>
        </motion.div>
      </section>

      <section id="engines" className="scroll-mt-20 border-y border-clavicule-line/60 bg-clavicule-obsidian/70">
        <div className="mx-auto max-w-7xl px-5 py-16 sm:px-8 lg:py-20">
          <div className="mb-9 max-w-2xl">
            <div className="cv-kicker">Three intelligence layers</div>
            <h2 className="cv-display mt-3 text-4xl leading-tight sm:text-5xl">
              One repository. Three ways to understand it.
            </h2>
            <p className="mt-4 text-sm leading-7 text-clavicule-muted">
              Clavicule turns source evidence into project context and a graph you can inspect.
            </p>
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            {ENGINES.map((engine) => (
              <article key={engine.number} className="cv-panel group p-5 transition-colors hover:border-clavicule-gold/30 sm:p-6">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] tracking-[0.14em] text-clavicule-subtle">{engine.number}</span>
                  <engine.icon
                    className={`h-5 w-5 ${engine.tone === "gold" ? "text-clavicule-gold" : "text-clavicule-violet"}`}
                    strokeWidth={1.5}
                  />
                </div>
                <h3 className="mt-7 text-sm font-semibold tracking-wide text-clavicule-ivory">{engine.title}</h3>
                <p className="mt-2 text-xs leading-6 text-clavicule-muted">{engine.description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section id="capabilities" className="scroll-mt-20 mx-auto max-w-7xl px-5 py-16 sm:px-8 lg:py-20">
        <div className="mb-9 flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <div className="cv-kicker">Explore with evidence</div>
            <h2 className="cv-display mt-3 text-4xl leading-tight sm:text-5xl">A map made to be followed.</h2>
          </div>
          <p className="max-w-md text-sm leading-6 text-clavicule-muted">
            Move between the views already available in the workspace. Each result comes from your selected repository.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {CAPABILITIES.map((item, index) => (
            <article key={item.title} className="cv-card min-h-40 p-5">
              <div className="flex items-start justify-between">
                <item.icon className="h-5 w-5 text-clavicule-gold" strokeWidth={1.6} />
                <span className="font-mono text-[9px] tracking-[0.14em] text-clavicule-subtle">
                  0{index + 1}
                </span>
              </div>
              <h3 className="mt-5 text-sm font-semibold text-clavicule-ivory">{item.title}</h3>
              <p className="mt-2 text-xs leading-6 text-clavicule-muted">{item.description}</p>
            </article>
          ))}
        </div>
      </section>

      <section id="method" className="scroll-mt-20 border-y border-clavicule-line/60 bg-clavicule-obsidian/65">
        <div className="mx-auto grid max-w-7xl gap-10 px-5 py-16 sm:px-8 lg:grid-cols-[0.8fr_1.2fr] lg:items-center lg:py-20">
          <div>
            <div className="cv-kicker">From upload to understanding</div>
            <h2 className="cv-display mt-3 text-4xl leading-tight sm:text-5xl">A careful path through unfamiliar code.</h2>
            <p className="mt-4 text-sm leading-7 text-clavicule-muted">
              Static analysis builds a navigable map while keeping the original source untouched.
            </p>
          </div>
          <div className="space-y-3">
            {STEPS.map((step) => (
              <div key={step.number} className="cv-panel flex gap-4 p-4 sm:gap-5 sm:p-5">
                <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-clavicule-gold/20 bg-clavicule-gold/5">
                  <step.icon className="h-4 w-4 text-clavicule-gold" strokeWidth={1.6} />
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="font-mono text-[9px] tracking-[0.15em] text-clavicule-gold">STEP {step.number}</span>
                    <h3 className="text-sm font-semibold text-clavicule-ivory">{step.title}</h3>
                  </div>
                  <p className="mt-1.5 text-xs leading-5 text-clavicule-muted">{step.description}</p>
                </div>
                <ArrowRight className="mt-3 hidden h-4 w-4 shrink-0 text-clavicule-subtle sm:block" />
              </div>
            ))}
          </div>
        </div>
      </section>
    </main>

    <footer className="mx-auto flex max-w-7xl flex-col gap-5 px-5 py-8 sm:flex-row sm:items-center sm:justify-between sm:px-8">
      <div className="flex items-center gap-4">
        <Logo size="sm" />
        <span className="h-7 w-px bg-clavicule-line" aria-hidden="true" />
        <span className="text-[11px] text-clavicule-subtle">Built by Team Eternals</span>
      </div>
      <p className="max-w-lg text-[11px] leading-5 text-clavicule-subtle sm:text-right">
        Read-only by design. Repository source is analyzed, never executed by the frontend.
      </p>
    </footer>
  </div>
);
