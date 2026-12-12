import React from "react";
import { motion } from "framer-motion";
import {
  ArrowDown,
  ArrowRight,
  Code2,
  Play,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { Logo } from "./Logo";
import { LaptopScrollScene } from "./LaptopScrollScene";
import { ParticleOwlCanvas } from "./ParticleOwlCanvas";

interface LandingPageProps {
  onExploreClick: () => void;
  onTryDemo: () => void;
  isLoadingDemo: boolean;
}

const ENGINES = [
  {
    number: "01",
    title: "Source Intelligence",
    icon: `${import.meta.env.BASE_URL}icons/icon-source-intelligence.png`,
    description:
      "Extract definitions, imports, calls and source locations without executing repository code.",
    tone: "gold",
  },
  {
    number: "02",
    title: "Project Intelligence",
    icon: `${import.meta.env.BASE_URL}icons/icon-project-intelligence.png`,
    description:
      "Read project manifests and framework signals, then inspect confidence-backed evidence and architecture findings in the workspace.",
    tone: "violet",
  },
  {
    number: "03",
    title: "Graph Intelligence",
    icon: `${import.meta.env.BASE_URL}icons/icon-graph-intelligence.png`,
    description:
      "Connect code relationships into navigable architecture, dependency, call and impact views.",
    tone: "gold",
  },
];

const CAPABILITIES = [
  {
    icon: `${import.meta.env.BASE_URL}icons/icon-architecture.png`,
    title: "Architecture & dependencies",
    description:
      "Explore the returned graph, filter relationship types, isolate a node and follow its connections.",
  },
  {
    icon: `${import.meta.env.BASE_URL}icons/icon-execution-flow.png`,
    title: "Call graph & execution flow",
    description:
      "Trace statically detected callers and entry-point flows, with inferred relationships kept visible.",
  },
  {
    icon: `${import.meta.env.BASE_URL}icons/icon-source-explorer.png`,
    title: "Read-only source explorer",
    description:
      "Open analyzed files at their referenced lines. Source remains read-only throughout the workspace.",
  },
  {
    icon: `${import.meta.env.BASE_URL}icons/icon-change-impact.png`,
    title: "Change impact",
    description:
      "Inspect the existing impact report to see confirmed and uncertain downstream relationships.",
  },
  {
    icon: `${import.meta.env.BASE_URL}icons/icon-symbol-filtering.png`,
    title: "Graph-local symbol filtering",
    description:
      "Filter symbols in the currently loaded graph by name, label or file path.",
  },
  {
    icon: `${import.meta.env.BASE_URL}icons/icon-slm-analyst.png`,
    title: "Local SLM analyst",
    description:
      "Ask repository questions in the SynthLM tab and review verified path:line citations, deterministic run commands, and honest refusals.",
  },
];

const STEPS = [
  {
    number: "01",
    title: "Choose a repository",
    description: "Upload a ZIP archive or import a public GitHub repository.",
    icon: `${import.meta.env.BASE_URL}icons/icon-upload.png`,
  },
  {
    number: "02",
    title: "Build a source-backed map",
    description: "Static analysis extracts code facts and relationships from the selected project.",
    icon: `${import.meta.env.BASE_URL}icons/icon-build.png`,
  },
  {
    number: "03",
    title: "Explore what connects",
    description: "Move from graph relationships to source, flow and impact views.",
    icon: `${import.meta.env.BASE_URL}icons/icon-explore.png`,
  },
];

export const LandingPage: React.FC<LandingPageProps> = ({
  onExploreClick,
  onTryDemo,
  isLoadingDemo,
}) => (
  <div id="top" className="cv-app cv-landing relative isolate min-h-screen overflow-hidden">
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <ParticleOwlCanvas className="absolute right-[-8rem] top-[7rem] h-[28rem] w-[28rem] max-w-none opacity-50 [mask-image:radial-gradient(circle_at_center,black_62%,transparent_88%)] sm:right-[1rem] sm:top-[7.5rem] sm:h-[40rem] sm:w-[58rem] sm:opacity-80" />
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
            <span className="hidden sm:inline">{isLoadingDemo ? "Opening presentation..." : "Presentation mode"}</span>
            <span className="sm:hidden">{isLoadingDemo ? "Loading" : "Presentation"}</span>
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

    <LaptopScrollScene />

    <main>
      <section className="relative mx-auto grid max-w-7xl items-center gap-14 px-5 pb-20 pt-16 sm:px-8 sm:pt-24 lg:grid-cols-[0.94fr_1.06fr] lg:gap-12 lg:pb-28 lg:pt-24">
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.55, ease: "easeOut" }}
          className="relative z-10 max-w-2xl"
        >
          <img
            src={`${import.meta.env.BASE_URL}logo-owl.png`}
            alt=""
            aria-hidden="true"
            draggable={false}
            className="mb-6 h-28 w-auto drop-shadow-[0_12px_32px_rgba(128,82,165,0.35)]"
          />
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
              {isLoadingDemo ? "Opening presentation..." : "Presentation mode"}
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

        <div aria-hidden="true" className="relative hidden lg:block" />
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
                  <img
                    src={engine.icon}
                    alt=""
                    aria-hidden="true"
                    draggable={false}
                    className="h-16 w-16 object-contain"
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
                <img src={item.icon} alt="" aria-hidden="true" draggable={false} className="h-14 w-14 object-contain" />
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
                <img
                  src={step.icon}
                  alt=""
                  aria-hidden="true"
                  draggable={false}
                  className="h-12 w-12 shrink-0 object-contain"
                />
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
