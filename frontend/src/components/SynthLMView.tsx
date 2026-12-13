import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  BrainCircuit,
  Check,
  ChevronRight,
  Copy,
  Cpu,
  FileCode2,
  Folder,
  Gauge,
  ListTree,
  Loader2,
  Plug,
  PlugZap,
  RefreshCw,
  ScanLine,
  Send,
  Server,
  ShieldCheck,
  ShieldAlert,
  Sparkles,
  Square,
  Terminal,
  Wand2,
} from "lucide-react";
import { ApiError, api } from "../api/client";
import type {
  SynthLmChatRequest,
  SynthLmCitation,
  SynthLmEvidence,
  SynthLmHandoff,
  SynthLmIndexState,
  SynthLmLlmKind,
  SynthLmMode,
  SynthLmReport,
  SynthLmSelftest,
  SynthLmStreamEvent,
  SynthLmTree,
  SynthLmTreeFile,
} from "../types/api";

interface SynthLMViewProps {
  projectId: string;
  projectName: string;
  projectSourceType: "zip" | "github" | "demo";
  projectSourceUrl?: string | null;
  onOpenSource: (filePath: string, line?: number) => void;
  onImportRepository: () => void;
}

type SynthLmTab = "ask" | "repository" | "model" | "connect";

interface WorkStep {
  id: string;
  kind: string;
  label: string;
  detail?: string;
  citations?: SynthLmCitation[];
}

interface UserTurn {
  id: string;
  role: "user";
  content: string;
}

interface AssistantTurn {
  id: string;
  role: "assistant";
  question: string;
  answer: string;
  streaming: boolean;
  mode?: string;
  intent?: string;
  grounded?: boolean;
  citations: SynthLmCitation[];
  evidence: SynthLmEvidence[];
  steps: WorkStep[];
  thinking?: string;
  sentTokens?: number;
  promptTokens?: number;
  repoTokens?: number;
  briefTokens?: number;
  ratio?: number | null;
  model?: string | null;
  slmCalls?: number;
  error?: string;
  handoff?: SynthLmHandoff;
}

type ChatTurn = UserTurn | AssistantTurn;

const TABS: Array<{ id: SynthLmTab; label: string; icon: typeof Sparkles }> = [
  { id: "ask", label: "Ask", icon: Sparkles },
  { id: "repository", label: "Repository", icon: ListTree },
  { id: "model", label: "Model", icon: Cpu },
  { id: "connect", label: "Connect LLM", icon: Plug },
];

const MODES: Array<{ id: SynthLmMode; label: string; hint: string }> = [
  { id: "direct", label: "Direct", hint: "synthLM answers alone — deterministic routes cost 0 tokens" },
  { id: "connected", label: "Connected LLM", hint: "your LLM asks synthLM sub-questions, then answers — you see the whole conversation" },
];

const STARTERS = [
  "What does this project do?",
  "How do I run it locally?",
  "Where is the entry point?",
  "Which files handle persistence?",
  "What breaks if I change the main module?",
  "Show me README.md",
];

const PROVIDER_DEFAULTS: Record<SynthLmLlmKind, string> = {
  ollama: "http://127.0.0.1:11434",
  openai: "https://api.openai.com/v1",
  anthropic: "https://api.anthropic.com",
  subagent: "",
};

function errText(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return String(error);
}

function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat("en-US").format(value);
}

function renderInline(text: string): React.ReactNode[] {
  return text.split(/(`[^`\n]+`)/g).map((piece, index) => {
    if (piece.startsWith("`") && piece.endsWith("`") && piece.length > 2) {
      return (
        <code
          key={index}
          className="rounded bg-clavicule-elevated px-1 py-0.5 font-mono text-[11px] text-clavicule-gold"
        >
          {piece.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={index}>{piece}</React.Fragment>;
  });
}

const AnswerBody: React.FC<{ text: string; live?: boolean }> = ({ text, live }) => {
  const parts = text.split("```");
  return (
    <div className={`space-y-2 text-sm leading-relaxed text-clavicule-ivory${live ? " v2-caret" : ""}`}>
      {parts.map((part, index) =>
        index % 2 === 1 ? (
          <pre
            key={index}
            className="overflow-x-auto rounded-lg border border-clavicule-line bg-clavicule-void/70 p-3 font-mono text-[11px] leading-relaxed text-clavicule-muted"
          >
            {part.replace(/^[a-zA-Z0-9+-]*\n/, "")}
          </pre>
        ) : part.trim() ? (
          <p key={index} className="whitespace-pre-wrap">
            {renderInline(part)}
          </p>
        ) : null
      )}
    </div>
  );
};

function Metric({
  label,
  value,
  hint,
}: {
  label: string;
  value: React.ReactNode;
  hint?: string;
}) {
  return (
    <div className="rounded-lg border border-clavicule-line bg-clavicule-void/40 px-3 py-2">
      <div className="font-mono text-[9px] uppercase tracking-[0.16em] text-clavicule-subtle">
        {label}
      </div>
      <div className="mt-1 text-sm font-semibold text-clavicule-ivory">{value}</div>
      {hint && <div className="mt-0.5 text-[10px] text-clavicule-subtle">{hint}</div>}
    </div>
  );
}

function StatusPill({
  tone,
  children,
}: {
  tone: "success" | "danger" | "neutral";
  children: React.ReactNode;
}) {
  const style =
    tone === "success"
      ? {
          color: "var(--cv-success)",
          borderColor: "var(--cv-success-line)",
          backgroundColor: "var(--cv-success-wash)",
        }
      : tone === "danger"
        ? {
            color: "var(--cv-danger)",
            borderColor: "var(--cv-danger-line)",
            backgroundColor: "var(--cv-danger-wash)",
          }
        : undefined;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase tracking-[0.08em] ${
        tone === "neutral"
          ? "border-clavicule-line text-clavicule-muted"
          : ""
      }`}
      style={style}
    >
      {children}
    </span>
  );
}

export const SynthLMView: React.FC<SynthLMViewProps> = ({
  projectId,
  projectName,
  projectSourceType,
  projectSourceUrl,
  onOpenSource,
  onImportRepository,
}) => {
  const [tab, setTab] = useState<SynthLmTab>("ask");
  const [state, setState] = useState<SynthLmIndexState | null>(null);
  const [initialLoading, setInitialLoading] = useState(true);
  const [indexing, setIndexing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [mode, setMode] = useState<SynthLmMode>("direct");
  const [sending, setSending] = useState(false);

  const [tree, setTree] = useState<SynthLmTree | null>(null);
  const [treeLoading, setTreeLoading] = useState(false);
  const [annotating, setAnnotating] = useState(false);

  const [report, setReport] = useState<SynthLmReport | null>(null);
  const [selftest, setSelftest] = useState<SynthLmSelftest | null>(null);
  const [selftestBusy, setSelftestBusy] = useState(false);

  const [llmModels, setLlmModels] = useState<Array<{ name: string; size_gb: number }>>([]);
  const [llmKind, setLlmKind] = useState<SynthLmLlmKind>("ollama");
  const [llmBase, setLlmBase] = useState(PROVIDER_DEFAULTS.ollama);
  const [llmModel, setLlmModel] = useState("");
  const [llmKey, setLlmKey] = useState("");
  const [llmBusy, setLlmBusy] = useState(false);
  const [llmStatus, setLlmStatus] = useState<string | null>(null);
  const [discovered, setDiscovered] = useState<string[]>([]);

  const [handoffBusy, setHandoffBusy] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const noticeTimer = useRef<number | null>(null);
  const idCounter = useRef(0);
  const makeId = () => {
    idCounter.current += 1;
    return `t${idCounter.current}`;
  };

  const flash = (message: string) => {
    setNotice(message);
    if (noticeTimer.current) window.clearTimeout(noticeTimer.current);
    noticeTimer.current = window.setTimeout(() => setNotice(null), 4000);
  };

  useEffect(() => {
    return () => {
      if (noticeTimer.current) window.clearTimeout(noticeTimer.current);
      abortRef.current?.abort();
    };
  }, []);

  // Load the analyst for this project; index on first visit (workspace is
  // already extracted by the platform, so there is no second clone step).
  useEffect(() => {
    let cancelled = false;
    abortRef.current?.abort();
    setInitialLoading(true);
    setError(null);
    setState(null);
    setTree(null);
    setReport(null);
    setSelftest(null);
    setTurns([]);
    setNotice(null);
    setIndexing(false);
    setSending(false);

    api.synthlm
      .state(projectId)
      .then(async (snapshot) => {
        if (cancelled) return;
        setState(snapshot);
        if (!snapshot.indexed) {
          setIndexing(true);
          try {
            const built = await api.synthlm.index(projectId);
            if (!cancelled) setState(built);
          } catch (err) {
            if (!cancelled) setError(errText(err));
          } finally {
            if (!cancelled) setIndexing(false);
          }
        }
      })
      .catch((err) => {
        if (!cancelled) setError(errText(err));
      })
      .finally(() => {
        if (!cancelled) setInitialLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [projectId]);

  // Lazy-load the repository tree and model card for their tabs.
  useEffect(() => {
    if (tab !== "repository" || !state?.indexed || tree) return;
    let cancelled = false;
    setTreeLoading(true);
    api.synthlm
      .tree(projectId)
      .then((data) => {
        if (!cancelled) setTree(data);
      })
      .catch((err) => {
        if (!cancelled) setError(errText(err));
      })
      .finally(() => {
        if (!cancelled) setTreeLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [tab, state?.indexed, tree, projectId]);

  useEffect(() => {
    if (tab !== "model" || report) return;
    let cancelled = false;
    api.synthlm
      .report(projectId)
      .then((data) => {
        if (!cancelled) setReport(data);
      })
      .catch((err) => {
        if (!cancelled) setError(errText(err));
      });
    return () => {
      cancelled = true;
    };
  }, [tab, report, projectId]);

  useEffect(() => {
    if (tab !== "connect") return;
    let cancelled = false;
    api.synthlm
      .llmModels(projectId)
      .then((data) => {
        if (cancelled) return;
        setLlmModels(data.ollama_models);
        const cfg = data.configured ?? state?.llm;
        if (cfg) {
          setLlmKind(cfg.kind as SynthLmLlmKind);
          setLlmBase(cfg.base_url || PROVIDER_DEFAULTS[cfg.kind as SynthLmLlmKind] || "");
          setLlmModel(cfg.model);
        }
      })
      .catch(() => {
        // Model discovery is optional; the form still works without it.
      });
    return () => {
      cancelled = true;
    };
  }, [tab, projectId, state?.llm]);

  const patchTurn = (id: string, update: (turn: AssistantTurn) => AssistantTurn) => {
    setTurns((prev) =>
      prev.map((turn) =>
        turn.id === id && turn.role === "assistant" ? update(turn) : turn
      )
    );
  };

  const appendStep = (
    id: string,
    step: Omit<WorkStep, "id">,
    extra?: Partial<AssistantTurn>
  ) => {
    patchTurn(id, (turn) => ({
      ...turn,
      ...extra,
      steps: [...turn.steps, { id: makeId(), ...step }],
    }));
  };

  const mergeCitations = (
    current: SynthLmCitation[],
    incoming: SynthLmCitation[] | undefined
  ) => {
    if (!incoming?.length) return current;
    const seen = new Set(current.map((c) => `${c.path}:${c.line}-${c.end ?? c.line}`));
    return [
      ...current,
      ...incoming.filter((c) => !seen.has(`${c.path}:${c.line}-${c.end ?? c.line}`)),
    ];
  };

  const send = async (raw: string) => {
    const question = raw.trim();
    if (!question || sending || !state?.indexed) return;

    const history = turns
      .slice(-6)
      .map((turn) =>
        turn.role === "user"
          ? { role: "user" as const, content: turn.content }
          : { role: "assistant" as const, content: turn.answer }
      )
      .filter((turn) => turn.content.trim().length > 0);

    const userTurn: UserTurn = { id: makeId(), role: "user", content: question };
    const assistantId = makeId();
    const assistantTurn: AssistantTurn = {
      id: assistantId,
      role: "assistant",
      question,
      answer: "",
      streaming: true,
      citations: [],
      evidence: [],
      steps: [],
    };

    setTurns((prev) => [...prev, userTurn, assistantTurn]);
    setInput("");
    setSending(true);
    setError(null);

    const controller = new AbortController();
    abortRef.current = controller;

    const handler = (event: SynthLmStreamEvent) => {
      switch (event.type) {
        case "meta":
          patchTurn(assistantId, (turn) => ({
            ...turn,
            intent: event.intent ?? turn.intent,
            mode: event.mode ?? turn.mode,
            sentTokens: event.sent_tokens ?? turn.sentTokens,
            repoTokens: event.repo_tokens ?? turn.repoTokens,
            evidence: event.evidence?.length ? event.evidence : turn.evidence,
            citations: mergeCitations(turn.citations, event.citations),
          }));
          break;
        case "token":
          patchTurn(assistantId, (turn) => ({
            ...turn,
            answer: turn.answer + (event.text ?? ""),
          }));
          break;
        case "replace":
          patchTurn(assistantId, (turn) => ({
            ...turn,
            answer: event.answer ?? turn.answer,
          }));
          break;
        case "repairing":
          appendStep(assistantId, {
            kind: "repair",
            label: "Answer failed citation check — repairing once",
          });
          break;
        case "briefing":
          appendStep(assistantId, {
            kind: "brief",
            label: "Expanding into a senior-engineer briefing",
          });
          break;
        case "connected":
          appendStep(assistantId, {
            kind: "connect",
            label: event.model
              ? `Larger model connected: ${event.model} (${event.kind ?? "provider"})`
              : "No larger model connected",
          });
          break;
        case "step":
          appendStep(
            assistantId,
            {
              kind: "slm",
              label: `synthLM pass · ${event.intent ?? "code"}`,
              detail: event.answer,
              citations: event.citations,
            },
            {
              citations: mergeCitations([], event.citations),
              grounded: event.grounded,
              sentTokens: event.sent_tokens,
            }
          );
          break;
        case "brief":
          appendStep(
            assistantId,
            {
              kind: "brief",
              label: `Handoff brief · ${formatNumber(event.tokens)} tokens`,
              detail:
                event.saved_vs_repo !== undefined
                  ? `${event.saved_vs_repo}× smaller than the raw repository`
                  : undefined,
            },
            { briefTokens: event.tokens }
          );
          break;
        case "ask":
          appendStep(assistantId, {
            kind: "ask",
            label: `LLM asks synthLM: ${event.question}`,
          });
          break;
        case "slm":
          appendStep(
            assistantId,
            {
              kind: "slm",
              label: `synthLM → ${event.question ?? "sub-question"}`,
              detail: event.answer,
              citations: event.citations,
            },
            {
              citations: mergeCitations([], event.citations),
              slmCalls: event.slm_calls,
            }
          );
          break;
        case "packet":
          appendStep(assistantId, {
            kind: "packet",
            label: `Subagent packet ready (${event.model ?? "coder"})`,
            detail: (event.prompt ?? "").slice(0, 400),
          });
          break;
        case "think":
          patchTurn(assistantId, (turn) => ({
            ...turn,
            thinking: `${turn.thinking ?? ""}${event.text ?? ""}`,
          }));
          break;
        case "final":
          patchTurn(assistantId, (turn) => ({
            ...turn,
            answer: event.text ?? turn.answer,
          }));
          break;
        case "done":
          patchTurn(assistantId, (turn) => ({
            ...turn,
            answer: event.answer || turn.answer,
            citations: mergeCitations(turn.citations, event.citations),
            grounded: event.grounded ?? turn.grounded,
            mode: event.mode ?? turn.mode,
            promptTokens: event.prompt_tokens ?? turn.promptTokens,
            repoTokens: event.repo_tokens ?? turn.repoTokens,
            ratio: event.ratio ?? turn.ratio,
            model: event.model ?? turn.model,
            slmCalls: event.slm_calls ?? turn.slmCalls,
            streaming: false,
          }));
          break;
        case "error":
          patchTurn(assistantId, (turn) => ({
            ...turn,
            error: event.message ?? "synthLM returned an error.",
            streaming: false,
          }));
          break;
        default:
          break;
      }
    };

    try {
      if (mode === "connected") {
        await api.synthlm.connected(
          projectId,
          { question, budget: 1500 },
          handler,
          controller.signal
        );
      } else {
        const payload: SynthLmChatRequest = { question, budget: 1300, history };
        await api.synthlm.chat(projectId, payload, handler, controller.signal);
      }
    } catch (err) {
      if (!(err instanceof ApiError && err.kind === "aborted")) {
        patchTurn(assistantId, (turn) => ({ ...turn, error: errText(err) }));
      }
    } finally {
      patchTurn(assistantId, (turn) => ({ ...turn, streaming: false }));
      setSending(false);
      abortRef.current = null;
    }
  };

  const stop = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setSending(false);
  };

  const runIndex = async (rebuild: boolean) => {
    setIndexing(true);
    setError(null);
    try {
      const built = await api.synthlm.index(projectId, rebuild);
      setState(built);
      setTree(null);
      flash(rebuild ? "Repository re-indexed." : "Repository indexed.");
    } catch (err) {
      setError(errText(err));
    } finally {
      setIndexing(false);
    }
  };

  const annotate = async () => {
    setAnnotating(true);
    setError(null);
    try {
      const data = await api.synthlm.annotate(projectId);
      setTree((prev) =>
        prev ? { ...prev, notes: { ...prev.notes, ...data.notes } } : prev
      );
      flash(data.cached ? "Folder notes loaded from cache." : "Folder notes generated.");
    } catch (err) {
      setError(errText(err));
    } finally {
      setAnnotating(false);
    }
  };

  const copy = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      flash(`${label} copied.`);
    } catch {
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      try {
        document.execCommand("copy");
        flash(`${label} copied.`);
      } catch {
        setError("Clipboard is unavailable in this browser.");
      } finally {
        document.body.removeChild(area);
      }
    }
  };

  const requestHandoff = async (turn: AssistantTurn) => {
    setHandoffBusy(turn.id);
    setError(null);
    try {
      const pack = await api.synthlm.handoff(projectId, {
        question: turn.question,
        answer: turn.answer,
        citations: turn.citations,
      });
      patchTurn(turn.id, (current) => ({ ...current, handoff: pack }));
    } catch (err) {
      setError(errText(err));
    } finally {
      setHandoffBusy(null);
    }
  };

  const discover = async () => {
    setLlmBusy(true);
    setLlmStatus(null);
    try {
      const data = await api.synthlm.llmDiscover(projectId, {
        kind: llmKind,
        base_url: llmBase,
        api_key: llmKey,
      });
      setDiscovered(data.models);
      setLlmStatus(data.detail);
    } catch (err) {
      setLlmStatus(errText(err));
    } finally {
      setLlmBusy(false);
    }
  };

  const connectLlm = async () => {
    setLlmBusy(true);
    setLlmStatus(null);
    try {
      const data = await api.synthlm.llmConfig(projectId, {
        kind: llmKind,
        base_url: llmBase,
        model: llmModel,
        api_key: llmKey,
      });
      setLlmStatus(
        `${data.detail}${data.reachable ? " · connected" : " · saved, not reachable"}`
      );
      if (data.configured) {
        setState((prev) => (prev ? { ...prev, llm: data.configured } : prev));
      }
    } catch (err) {
      setLlmStatus(errText(err));
    } finally {
      setLlmBusy(false);
    }
  };

  const disconnectLlm = async () => {
    setLlmBusy(true);
    setError(null);
    try {
      await api.synthlm.llmDisconnect(projectId);
      setState((prev) => (prev ? { ...prev, llm: null } : prev));
      setLlmStatus("Disconnected.");
      setDiscovered([]);
    } catch (err) {
      setLlmStatus(errText(err));
    } finally {
      setLlmBusy(false);
    }
  };

  const runSelftest = async () => {
    setSelftestBusy(true);
    setError(null);
    try {
      setSelftest(await api.synthlm.selftest(projectId));
    } catch (err) {
      setError(errText(err));
    } finally {
      setSelftestBusy(false);
    }
  };

  const groups = useMemo(() => {
    const map = new Map<string, SynthLmTreeFile[]>();
    for (const file of tree?.files ?? []) {
      const slash = file.rel.indexOf("/");
      const key = slash >= 0 ? file.rel.slice(0, slash) : "(root)";
      const bucket = map.get(key) ?? [];
      bucket.push(file);
      map.set(key, bucket);
    }
    return Array.from(map.entries())
      .map(([name, files]) => ({
        name,
        files: files.sort((a, b) => a.rel.localeCompare(b.rel)),
      }))
      .sort((a, b) =>
        a.name === "(root)" ? -1 : b.name === "(root)" ? 1 : a.name.localeCompare(b.name)
      );
  }, [tree]);

  const commands = state?.commands?.commands ?? [];
  const stats = state?.stats;
  const llmConnected = Boolean(state?.llm?.model);
  const modelOnline = Boolean(state?.model?.online);
  const tagPresent = Boolean(state?.model?.model_present);

  const training = (report?.training ?? {}) as Record<string, unknown>;
  const unseen = (report?.unseen ?? {}) as {
    pipeline_all?: { n?: number; acc?: number };
    pipeline_by_kind?: Record<string, { n?: number; acc?: number }>;
    pipeline_grounded?: number;
    pipeline_total_sent?: number;
    base_symbol_module?: { n?: number; acc?: number };
    tuned_symbol_module_same_rows?: { n?: number; acc?: number };
    repos?: string[];
  };
  const live = (report?.live ?? {}) as {
    n?: number;
    path_acc_live?: number | null;
    invented?: number;
    seconds?: number;
  };
  const kindRows = Array.from(
    new Set([
      ...Object.keys(report?.before_kinds ?? {}),
      ...Object.keys(report?.after_kinds ?? {}),
    ])
  )
    .filter((kind) => kind !== "_all")
    .map((kind) => ({
      kind,
      n: Number(report?.after_kinds?.[kind]?.n ?? report?.before_kinds?.[kind]?.n ?? 0),
      beforePath: report?.before_kinds?.[kind]?.path_acc,
      afterPath: report?.after_kinds?.[kind]?.path_acc,
      beforeCmd: report?.before_kinds?.[kind]?.cmd_acc,
      afterCmd: report?.after_kinds?.[kind]?.cmd_acc,
      refusal: report?.after_kinds?.[kind]?.refusal_acc,
    }))
    .sort((a, b) => b.n - a.n);
  const pct = (value: unknown) =>
    value === null || value === undefined
      ? "—"
      : `${Math.round(Number(value) * 1000) / 10}%`;
  const trainText = (key: string, fallback = "—") =>
    training[key] === undefined || training[key] === null
      ? fallback
      : String(training[key]);

  if (initialLoading) {
    return (
      <div className="mx-auto max-w-6xl p-4 sm:p-6">
        <div className="cv-loading-state flex items-center gap-3 p-6 text-sm">
          <Loader2 className="h-4 w-4 animate-spin text-clavicule-gold" />
          Opening the SynthLM analyst for {projectName}…
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-4 p-4 sm:p-6">
      {/* Header */}
      <section className="cv-card p-5 sm:p-6" aria-labelledby="synthlm-title">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-clavicule-gold/25 bg-clavicule-gold/10">
              <BrainCircuit className="h-5 w-5 text-clavicule-gold" aria-hidden="true" />
            </div>
            <div>
              <div className="cv-kicker text-[9px]">Read-only local analyst</div>
              <h2 id="synthlm-title" className="mt-1 text-lg font-semibold text-clavicule-ivory">
                SynthLM
              </h2>
              <p className="mt-1 max-w-2xl text-xs leading-relaxed text-clavicule-muted">
                Indexes the same extracted workspace the analyzers use, answers from code with
                verified <span className="font-mono text-clavicule-gold">path:line</span> citations,
                and never writes or executes anything.
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {indexing ? (
              <StatusPill tone="neutral">
                <Loader2 className="h-3 w-3 animate-spin" /> Indexing
              </StatusPill>
            ) : state?.indexed ? (
              <StatusPill tone="success">
                <Check className="h-3 w-3" /> Indexed · {formatNumber(stats?.files)} files
              </StatusPill>
            ) : (
              <StatusPill tone="danger">
                <AlertTriangle className="h-3 w-3" /> Not indexed
              </StatusPill>
            )}
            <StatusPill tone={modelOnline ? "success" : "danger"}>
              <Server className="h-3 w-3" />
              {modelOnline ? "Ollama online" : "Ollama offline"}
            </StatusPill>
            <button
              type="button"
              onClick={() => void runIndex(true)}
              disabled={indexing || sending}
              className="cv-button cv-button-secondary min-h-9 text-xs"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${indexing ? "animate-spin" : ""}`} />
              Re-index
            </button>
          </div>
        </div>

        {notice && (
          <div
            role="status"
            className="mt-4 rounded-lg border border-clavicule-line bg-clavicule-gold/10 px-3 py-2 text-xs text-clavicule-ivory"
          >
            {notice}
          </div>
        )}

        {error && (
          <div role="alert" className="cv-error-state mt-4 p-3 text-left text-xs">
            <div className="flex items-start gap-2">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          </div>
        )}

        {!tagPresent && !indexing && (
          <p className="mt-3 text-[11px] text-clavicule-subtle">
            The <span className="font-mono">synthlm</span> Ollama tag was not found. Deterministic
            routes (commands, structure, impact, authorship, file display) still work; model answers
            need the tag.
          </p>
        )}
      </section>

      {/* Stats strip */}
      <section className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <Metric label="Files" value={formatNumber(stats?.files)} />
        <Metric label="Symbols" value={formatNumber(stats?.symbols)} />
        <Metric label="Call edges" value={formatNumber(stats?.calls)} />
        <Metric label="Lines" value={formatNumber(stats?.loc)} />
        <Metric
          label="Indexed tokens"
          value={formatNumber(stats?.index_tokens)}
          hint={state?.build_ms != null ? `${formatNumber(state.build_ms)} ms build` : undefined}
        />
        <Metric
          label="Source"
          value={projectSourceType === "github" ? "GitHub" : projectSourceType === "zip" ? "ZIP upload" : "Presentation"}
          hint={projectSourceUrl ?? projectName}
        />
      </section>

      {/* Tabs */}
      <div className="cv-tabs flex flex-wrap gap-1 p-1">
        {TABS.map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`cv-tab flex items-center gap-1.5 px-3 text-xs ${
                tab === item.id ? "is-active" : ""
              }`}
              aria-pressed={tab === item.id}
            >
              <Icon className="h-3.5 w-3.5" />
              {item.label}
              {item.id === "connect" && llmConnected && (
                <span className="ml-1 h-1.5 w-1.5 rounded-full bg-clavicule-success" />
              )}
            </button>
          );
        })}
      </div>

      {/* ASK */}
      {tab === "ask" && (
        <section className="cv-view-enter space-y-4">
          <div className="cv-card p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="cv-kicker text-[9px]">Answer mode</div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {MODES.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setMode(item.id)}
                      title={item.hint}
                      className={`cv-tab px-3 text-xs ${mode === item.id ? "is-active" : ""}`}
                      aria-pressed={mode === item.id}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="text-right text-[11px] text-clavicule-subtle">
                <div className="font-mono uppercase tracking-[0.12em]">
                  {mode === "direct" ? "Local SLM" : "Connected LLM"}
                </div>
                <div className="mt-1 max-w-sm">{MODES.find((item) => item.id === mode)?.hint}</div>
              </div>
            </div>

            {!modelOnline && (
              <p className="mt-3 rounded-lg border border-clavicule-line bg-clavicule-void/50 px-3 py-2 text-[11px] text-clavicule-muted">
                Ollama is not reachable from the backend. Deterministic routes still answer; model
                answers will return an error event.
              </p>
            )}
            {mode !== "direct" && !llmConnected && (
              <p className="mt-3 rounded-lg border border-clavicule-line bg-clavicule-void/50 px-3 py-2 text-[11px] text-clavicule-muted">
                No larger model is connected, so Connected LLM mode will stop at the
                configuration step.{" "}
                <button
                  type="button"
                  onClick={() => setTab("connect")}
                  className="font-medium text-clavicule-gold underline-offset-2 hover:underline"
                >
                  Connect one
                </button>
                .
              </p>
            )}
          </div>

          {!state?.indexed && (
            <div className="cv-empty-state space-y-3 p-5 text-sm">
              <p className="font-medium text-clavicule-ivory">
                {indexing ? "Indexing the repository…" : "This workspace is not indexed yet."}
              </p>
              <p className="text-xs text-clavicule-muted">
                SynthLM builds a local tree-sitter + BM25 index of the project files. It reads the
                workspace the platform already extracted, so there is nothing to re-upload.
              </p>
              {!indexing && (
                <button
                  type="button"
                  onClick={() => void runIndex(false)}
                  className="cv-button cv-button-primary min-h-9 text-xs"
                >
                  <ScanLine className="h-3.5 w-3.5" />
                  Index now
                </button>
              )}
            </div>
          )}

          {state?.indexed && (
            <div className="space-y-4">
              {turns.length === 0 && (
                <div className="cv-empty-state space-y-4 p-5 sm:p-6">
                  <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl border border-clavicule-gold/25 bg-clavicule-gold/10">
                    <Sparkles className="h-5 w-5 text-clavicule-gold" />
                  </div>
                  <div className="text-center">
                    <h3 className="text-sm font-semibold text-clavicule-ivory">
                      Ask {projectName} a question
                    </h3>
                    <p className="mx-auto mt-1 max-w-lg text-xs leading-relaxed text-clavicule-muted">
                      Every factual claim must carry a verified citation. If the answer is not in the
                      index, SynthLM says <span className="font-mono">NOT_IN_CONTEXT</span> instead of
                      guessing.
                    </p>
                  </div>
                  <div className="flex flex-wrap justify-center gap-2">
                    {STARTERS.map((starter) => (
                      <button
                        key={starter}
                        type="button"
                        onClick={() => void send(starter)}
                        className="cv-button cv-button-secondary min-h-9 px-3 text-[11px]"
                      >
                        {starter}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {turns.map((turn) =>
                turn.role === "user" ? (
                  <div key={turn.id} className="flex justify-end">
                    <div className="v2-msg-user max-w-2xl rounded-xl border border-clavicule-gold/25 bg-clavicule-gold/10 px-4 py-3 text-sm text-clavicule-ivory">
                      {turn.content}
                    </div>
                  </div>
                ) : (
                  <article key={turn.id} className={`cv-panel cv-view-enter v2-msg-assistant space-y-3 p-4 sm:p-5${turn.streaming ? " v2-glow-border" : ""}`}>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="cv-kicker text-[9px]">Answer</span>
                      {turn.intent && (
                        <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-clavicule-subtle">
                          {turn.intent}
                        </span>
                      )}
                      {turn.mode && (
                        <StatusPill tone="neutral">
                          {turn.mode === "deterministic" ? "0-token route" : turn.mode}
                        </StatusPill>
                      )}
                      {turn.grounded === true && (
                        <StatusPill tone="success">
                          <ShieldCheck className="h-3 w-3" /> Grounded
                        </StatusPill>
                      )}
                      {turn.grounded === false && (
                        <StatusPill tone="danger">
                          <ShieldAlert className="h-3 w-3" /> Unverified
                        </StatusPill>
                      )}
                      {turn.streaming && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-clavicule-muted">
                          <Loader2 className="h-3 w-3 animate-spin" /> thinking
                        </span>
                      )}
                      <span className="ml-auto flex flex-wrap items-center gap-3 text-[10px] text-clavicule-subtle">
                        {turn.sentTokens !== undefined && (
                          <span title="Prompt tokens sent to the model">
                            context {formatNumber(turn.sentTokens)}
                          </span>
                        )}
                        {turn.promptTokens !== undefined && (
                          <span>model {formatNumber(turn.promptTokens)} tok</span>
                        )}
                        {turn.ratio != null && <span>{turn.ratio}× smaller than repo</span>}
                        {turn.slmCalls !== undefined && <span>{turn.slmCalls} SLM call(s)</span>}
                        {turn.model && <span className="font-mono">{turn.model}</span>}
                      </span>
                    </div>

                    {turn.error && (
                      <div role="alert" className="cv-error-state p-3 text-xs">
                        <div className="flex items-start gap-2">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                          <span>{turn.error}</span>
                        </div>
                        {turn.error.toLowerCase().includes("connect") && (
                          <button
                            type="button"
                            onClick={() => setTab("connect")}
                            className="cv-button cv-button-secondary mt-2 min-h-8 text-[11px]"
                          >
                            <Plug className="h-3 w-3" /> Open connect
                          </button>
                        )}
                      </div>
                    )}

                    {turn.answer ? (
                      <AnswerBody text={turn.answer} live={turn.streaming} />
                    ) : (
                      !turn.error &&
                      turn.streaming && (
                        <p className="text-xs text-clavicule-muted">Retrieving evidence…</p>
                      )
                    )}

                    {turn.steps.length > 0 && (
                      <details
                        open={turn.steps.some((step) => step.kind === "ask" || step.kind === "slm")}
                        className="rounded-lg border border-clavicule-line bg-clavicule-void/40 p-3"
                      >
                        <summary className="cursor-pointer text-[11px] font-medium text-clavicule-muted">
                          Conversation trace · {turn.steps.length} step(s)
                        </summary>
                        <ol className="mt-2 space-y-2">
                          {turn.steps.map((step) => (
                            <li key={step.id} className="border-l border-clavicule-line pl-3">
                              <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-clavicule-gold">
                                {step.label}
                              </div>
                              {step.detail && (
                                <pre className="mt-1 whitespace-pre-wrap font-sans text-[11px] leading-relaxed text-clavicule-muted">
                                  {step.detail}
                                </pre>
                              )}
                              {step.citations && step.citations.length > 0 && (
                                <div className="mt-1 flex flex-wrap gap-1">
                                  {step.citations.map((citation, index) => (
                                    <CitationChip
                                      key={`${step.id}-${index}`}
                                      citation={citation}
                                      onOpenSource={onOpenSource}
                                    />
                                  ))}
                                </div>
                              )}
                            </li>
                          ))}
                        </ol>
                      </details>
                    )}

                    {turn.thinking && (
                      <details className="rounded-lg border border-clavicule-line bg-clavicule-void/40 p-3">
                        <summary className="cursor-pointer text-[11px] text-clavicule-muted">
                          Model reasoning
                        </summary>
                        <pre className="mt-2 whitespace-pre-wrap font-sans text-[11px] leading-relaxed text-clavicule-subtle">
                          {turn.thinking}
                        </pre>
                      </details>
                    )}

                    {turn.citations.length > 0 && (
                      <div className="border-t border-clavicule-line pt-3">
                        <div className="cv-kicker text-[9px]">Verified citations</div>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {turn.citations.map((citation, index) => (
                            <CitationChip
                              key={`${turn.id}-cite-${index}`}
                              citation={citation}
                              onOpenSource={onOpenSource}
                            />
                          ))}
                        </div>
                      </div>
                    )}

                    {turn.evidence.length > 0 && (
                      <details className="text-[11px] text-clavicule-muted">
                        <summary className="cursor-pointer">
                          Evidence retrieved ({turn.evidence.length})
                        </summary>
                        <ul className="mt-2 space-y-1">
                          {turn.evidence.map((item, index) => (
                            <li key={`${turn.id}-ev-${index}`} className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => onOpenSource(item.path, item.start)}
                                className="font-mono text-clavicule-violet hover:underline"
                              >
                                {item.path}:{item.start}-{item.end}
                              </button>
                              {item.score !== undefined && (
                                <span className="text-clavicule-subtle">
                                  score {item.score.toFixed(2)}
                                </span>
                              )}
                              {item.kind && (
                                <span className="text-clavicule-subtle">
                                  {item.kind}
                                  {item.name ? ` · ${item.name}` : ""}
                                </span>
                              )}
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}

                    <div className="flex flex-wrap items-center gap-2 border-t border-clavicule-line pt-3">
                      <button
                        type="button"
                        onClick={() => void requestHandoff(turn)}
                        disabled={!turn.answer || handoffBusy === turn.id}
                        className="cv-button cv-button-secondary min-h-8 text-[11px]"
                      >
                        {handoffBusy === turn.id ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <Wand2 className="h-3 w-3" />
                        )}
                        Handoff brief
                      </button>
                      {turn.answer && (
                        <button
                          type="button"
                          onClick={() => void copy(turn.answer, "Answer")}
                          className="cv-button cv-button-secondary min-h-8 text-[11px]"
                        >
                          <Copy className="h-3 w-3" />
                          Copy answer
                        </button>
                      )}
                    </div>

                    {turn.handoff && (
                      <div className="rounded-lg border border-clavicule-line bg-clavicule-void/50 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="cv-kicker text-[9px]">
                            Handoff brief · {formatNumber(turn.handoff.tokens)} tokens
                            {turn.handoff.saved_vs_repo !== undefined
                              ? ` · ${turn.handoff.saved_vs_repo}× smaller`
                              : ""}
                          </div>
                          <button
                            type="button"
                            onClick={() => void copy(turn.handoff?.markdown ?? "", "Handoff brief")}
                            className="cv-button cv-button-secondary min-h-7 text-[10px]"
                          >
                            <Copy className="h-3 w-3" />
                            Copy Markdown
                          </button>
                        </div>
                        <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap font-mono text-[10px] leading-relaxed text-clavicule-muted">
                          {turn.handoff.markdown}
                        </pre>
                      </div>
                    )}
                  </article>
                )
              )}
            </div>
          )}

          <form
            onSubmit={(event) => {
              event.preventDefault();
              void send(input);
            }}
            className="cv-card sticky bottom-4 flex flex-wrap items-center gap-2 p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder={
                state?.indexed
                  ? "Ask about files, symbols, commands, impact…"
                  : "Index the repository first"
              }
              disabled={!state?.indexed || indexing}
              className="cv-input min-w-0 flex-1 px-3 py-2 text-sm"
              aria-label="Ask SynthLM a question"
            />
            {sending ? (
              <button
                type="button"
                onClick={stop}
                className="cv-button cv-button-secondary min-h-10 text-xs"
              >
                <Square className="h-3.5 w-3.5" />
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={!state?.indexed || !input.trim()}
                className="cv-button cv-button-primary min-h-10 text-xs"
              >
                <Send className="h-3.5 w-3.5" />
                Ask
              </button>
            )}
          </form>
        </section>
      )}

      {/* REPOSITORY */}
      {tab === "repository" && (
        <section className="cv-view-enter space-y-4">
          <div className="cv-card space-y-3 p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="cv-kicker text-[9px]">Workspace source</div>
                <div className="mt-1 text-sm font-semibold text-clavicule-ivory">{projectName}</div>
                <div className="mt-0.5 text-[11px] text-clavicule-muted">
                  {projectSourceType === "github"
                    ? projectSourceUrl ?? "GitHub repository"
                    : projectSourceType === "zip"
                      ? "Uploaded ZIP archive"
                      : "Built-in presentation repository"}
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {projectSourceUrl && (
                  <a
                    href={projectSourceUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="cv-button cv-button-secondary min-h-9 text-xs"
                  >
                    <ArrowUpRight className="h-3.5 w-3.5" />
                    Open source
                  </a>
                )}
                <button
                  type="button"
                  onClick={onImportRepository}
                  className="cv-button cv-button-primary min-h-9 text-xs"
                >
                  <Folder className="h-3.5 w-3.5" />
                  Import different repository
                </button>
              </div>
            </div>
            <p className="text-[11px] leading-relaxed text-clavicule-subtle">
              Import a GitHub link or ZIP through the main flow once. The analyzers and SynthLM then
              share the same extracted workspace — no second clone, no duplicate path handling.
            </p>
            <div className="rounded-lg border border-clavicule-line bg-clavicule-void/40 p-2 font-mono text-[10px] text-clavicule-subtle">
              {state?.root ?? "workspace root unavailable"}
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
            <div className="cv-card p-4 sm:p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="cv-kicker text-[9px]">Indexed files</div>
                  <div className="mt-1 text-sm font-semibold text-clavicule-ivory">
                    {formatNumber(tree?.files.length)} files
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => void annotate()}
                    disabled={annotating || !state?.indexed}
                    className="cv-button cv-button-secondary min-h-8 text-[11px]"
                  >
                    {annotating ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <ScanLine className="h-3 w-3" />
                    )}
                    Annotate folders
                  </button>
                  <button
                    type="button"
                    onClick={() => void runIndex(true)}
                    disabled={indexing}
                    className="cv-button cv-button-secondary min-h-8 text-[11px]"
                  >
                    <RefreshCw className={`h-3 w-3 ${indexing ? "animate-spin" : ""}`} />
                    Re-index
                  </button>
                </div>
              </div>

              {treeLoading && (
                <div className="mt-4 flex items-center gap-2 text-xs text-clavicule-muted">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading tree…
                </div>
              )}

              {!treeLoading && groups.length > 0 && (
                <div className="mt-4 max-h-[26rem] space-y-3 overflow-auto pr-1">
                  {groups.map((group) => (
                    <div key={group.name}>
                      <div className="flex items-center gap-2">
                        <Folder className="h-3.5 w-3.5 text-clavicule-gold" />
                        <span className="font-mono text-[11px] text-clavicule-ivory">
                          {group.name}
                        </span>
                        <span className="text-[10px] text-clavicule-subtle">
                          {group.files.length} file(s)
                        </span>
                      </div>
                      {tree?.notes[group.name] && (
                        <p className="mt-1 pl-5 text-[11px] leading-relaxed text-clavicule-muted">
                          {tree.notes[group.name]}
                        </p>
                      )}
                      <ul className="mt-1 space-y-0.5 pl-5">
                        {group.files.map((file) => (
                          <li key={file.rel}>
                            <button
                              type="button"
                              onClick={() => onOpenSource(file.rel, 1)}
                              className="group flex w-full items-center gap-2 rounded px-1 py-0.5 text-left hover:bg-clavicule-elevated/60"
                            >
                              <FileCode2 className="h-3 w-3 shrink-0 text-clavicule-violet" />
                              <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-clavicule-muted group-hover:text-clavicule-ivory">
                                {file.rel}
                              </span>
                              <span className="shrink-0 text-[9px] text-clavicule-subtle">
                                {file.loc} loc
                                {file.symbols ? ` · ${file.symbols} sym` : ""}
                              </span>
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-4">
              <div className="cv-card p-4 sm:p-5">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="cv-kicker text-[9px]">Detected commands</div>
                    <div className="mt-1 text-sm font-semibold text-clavicule-ivory">
                      Runbook
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      void copy(commands.map((command) => command.cmd).join("\n"), "Commands")
                    }
                    disabled={commands.length === 0}
                    className="cv-button cv-button-secondary min-h-8 text-[11px]"
                  >
                    <Copy className="h-3 w-3" />
                    Copy all
                  </button>
                </div>
                {commands.length === 0 ? (
                  <p className="mt-3 text-[11px] text-clavicule-muted">
                    No manifest detected. Ask a question instead; SynthLM will not invent a command.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2">
                    {commands.map((command, index) => (
                      <li
                        key={`${command.cmd}-${index}`}
                        className="rounded-lg border border-clavicule-line bg-clavicule-void/40 p-2.5"
                      >
                        <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.08em] text-clavicule-gold">
                          <Terminal className="h-3 w-3" />
                          {command.label}
                          {command.cwd ? <span className="text-clavicule-subtle">· {command.cwd}</span> : null}
                        </div>
                        <div className="mt-1 break-all font-mono text-[11px] text-clavicule-ivory">
                          {command.cmd}
                        </div>
                        {command.why && (
                          <div className="mt-0.5 text-[10px] text-clavicule-subtle">
                            {command.why}
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="cv-card p-4 sm:p-5">
                <div className="cv-kicker text-[9px]">Languages</div>
                <div className="mt-2 space-y-1">
                  {Object.entries(stats?.languages ?? {})
                    .sort((a, b) => b[1] - a[1])
                    .slice(0, 8)
                    .map(([language, count]) => (
                      <div key={language} className="flex items-center gap-2 text-[11px]">
                        <span className="w-24 shrink-0 font-mono text-clavicule-muted">{language}</span>
                        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-clavicule-void">
                          <div
                            className="h-full rounded-full bg-clavicule-gold/70"
                            style={{
                              width: `${Math.max(
                                4,
                                (count / Math.max(1, stats?.files ?? 1)) * 100
                              )}%`,
                            }}
                          />
                        </div>
                        <span className="w-8 text-right text-clavicule-subtle">{count}</span>
                      </div>
                    ))}
                </div>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* MODEL */}
      {tab === "model" && (
        <section className="cv-view-enter space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="cv-card space-y-3 p-4 sm:p-5">
              <div>
                <div className="cv-kicker text-[9px]">The model</div>
                <div className="mt-1 text-sm font-semibold text-clavicule-ivory">
                  {trainText("delivered", "synthlm (QLoRA merged, GGUF q8_0)")}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-clavicule-muted">
                  Base: {trainText("base")}. A QLoRA adapter was trained on labels derived from
                  the repositories themselves — docstrings, manifests, the call graph, git — with
                  no teacher LLM. The untuned base stays installed for rollback and briefing.
                </p>
              </div>
              <dl className="space-y-1.5 text-[11px]">
                {[
                  ["Trainable weights", trainText("trainable")],
                  ["Recipe", trainText("recipe")],
                  ["Dataset", `${trainText("dataset_rows")} rows · ${trainText("dataset_split")}`],
                  ["Dataset mix", trainText("dataset_mix")],
                  ["Labels", trainText("labels")],
                  ["Training time", trainText("train_minutes")],
                ].map(([label, value]) => (
                  <div key={label} className="flex gap-2">
                    <dt className="w-28 shrink-0 font-mono text-[10px] uppercase tracking-[0.08em] text-clavicule-subtle">
                      {label}
                    </dt>
                    <dd className="min-w-0 flex-1 leading-relaxed text-clavicule-muted">{value}</dd>
                  </div>
                ))}
              </dl>
              <div className="border-t border-clavicule-line pt-3">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusPill tone={modelOnline ? "success" : "danger"}>
                    <Server className="h-3 w-3" />
                    {modelOnline ? "Ollama reachable" : "Ollama unreachable"}
                  </StatusPill>
                  <StatusPill tone={tagPresent ? "success" : "danger"}>
                    {tagPresent ? "synthlm tag present" : "synthlm tag missing"}
                  </StatusPill>
                </div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(state?.model?.models ?? []).map((model) => (
                    <span
                      key={model}
                      className="rounded border border-clavicule-line px-2 py-0.5 font-mono text-[10px] text-clavicule-muted"
                    >
                      {model}
                    </span>
                  ))}
                  {!modelOnline && (
                    <span className="text-[11px] text-clavicule-subtle">
                      Start Ollama and pull the model, then re-check.
                    </span>
                  )}
                </div>
              </div>
            </div>

            <div className="cv-card space-y-3 p-4 sm:p-5">
              <div>
                <div className="cv-kicker text-[9px]">Training curve</div>
                <div className="mt-1 text-sm font-semibold text-clavicule-ivory">
                  Loss {trainText("loss")}
                </div>
                <p className="mt-1 text-[11px] leading-relaxed text-clavicule-muted">
                  Mean token accuracy {trainText("token_accuracy")} over{" "}
                  {trainText("epochs", "2")} epochs. Prompts used the same retriever as live
                  inference, with the gold chunk force-included — the adapter learns to answer
                  from the excerpt and cite <span className="font-mono">path:line</span>, not to
                  memorise facts.
                </p>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-clavicule-void">
                <div
                  className="h-full rounded-full bg-clavicule-gold/70"
                  style={{ width: "83%" }}
                  title="Loss 1.94 → 0.32 is an 83% reduction"
                />
              </div>
              <p className="text-[10px] text-clavicule-subtle">
                Loss down 83% (1.94 → 0.32). Command exact-match is the honest weak spot on the
                held-out split (n=3); pure run/install/test questions now bypass the model via
                deterministic manifest listing.
              </p>
              <div className="border-t border-clavicule-line pt-3">
                <div className="cv-kicker text-[9px]">What each answer path costs</div>
                <ul className="mt-2 space-y-1 text-[11px] leading-relaxed text-clavicule-muted">
                  <li>Run / setup · structure · impact · authorship · file display — <span className="text-clavicule-ivory">0 model tokens</span> (computed, not generated)</li>
                  <li>Everything else — retrieval + synthLM, <span className="text-clavicule-ivory">~1.1k–2.1k sent tokens</span>, citations verified after</li>
                  <li>Briefing — synthlm-base expands one answer into a senior-engineer brief</li>
                </ul>
              </div>
            </div>
          </div>

          <div className="cv-card p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <div className="cv-kicker text-[9px]">Held-out evaluation · 55 questions</div>
                <p className="mt-1 max-w-xl text-[11px] leading-relaxed text-clavicule-subtle">
                  Questions never trained on. Base is the untuned synthlm-base; After is the
                  shipped synthlm. Rates show sample size — small-n rows are labelled, not hidden.
                </p>
              </div>
              {report?.after && (
                <span className="text-[11px] text-clavicule-subtle">
                  eval ran in {String(report.after.seconds ?? "—")}s
                </span>
              )}
            </div>
            {report?.after ? (
              <>
                <div className="mt-3 grid grid-cols-2 gap-2 lg:grid-cols-4">
                  <Metric
                    label="Path accuracy"
                    value={pct(report.after.path_acc)}
                    hint={`base ${pct(report.before?.path_acc)} · n=${formatNumber(Number(report.after.n ?? 0))}`}
                  />
                  <Metric
                    label="Refusal accuracy"
                    value={pct(report.after.refusal_acc)}
                    hint={`base ${pct(report.before?.refusal_acc)}`}
                  />
                  <Metric
                    label="Command exact-match"
                    value={pct(report.after.cmd_acc)}
                    hint={`base ${pct(report.before?.cmd_acc)} · n=3, see note`}
                  />
                  <Metric
                    label="Invented facts"
                    value={formatNumber(Number(report.after.invented ?? 0))}
                    hint={`base ${formatNumber(Number(report.before?.invented ?? 0))} over-refusals`}
                  />
                </div>
                {kindRows.length > 0 && (
                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full border-collapse text-left text-[11px]">
                      <thead>
                        <tr className="text-clavicule-subtle">
                          <th className="px-2 py-1 font-medium">Question kind</th>
                          <th className="px-2 py-1 font-medium">n</th>
                          <th className="px-2 py-1 font-medium">Path · base</th>
                          <th className="px-2 py-1 font-medium">Path · synthlm</th>
                          <th className="px-2 py-1 font-medium">Command · synthlm</th>
                          <th className="px-2 py-1 font-medium">Refusal</th>
                        </tr>
                      </thead>
                      <tbody>
                        {kindRows.map((row) => (
                          <tr key={row.kind} className="border-t border-clavicule-line/60">
                            <td className="px-2 py-1 font-mono capitalize text-clavicule-ivory">{row.kind}</td>
                            <td className="px-2 py-1 text-clavicule-muted">{row.n}</td>
                            <td className="px-2 py-1 text-clavicule-muted">{pct(row.beforePath)}</td>
                            <td className="px-2 py-1 text-clavicule-ivory">{pct(row.afterPath)}</td>
                            <td className="px-2 py-1 text-clavicule-muted">{pct(row.afterCmd)}</td>
                            <td className="px-2 py-1 text-clavicule-muted">{pct(row.refusal)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            ) : (
              <p className="mt-3 text-[11px] text-clavicule-muted">Loading evaluation data…</p>
            )}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="cv-card p-4 sm:p-5">
              <div className="cv-kicker text-[9px]">Unseen repositories</div>
              <p className="mt-1 text-[11px] leading-relaxed text-clavicule-subtle">
                95 questions across 10 repositories the model never trained on (
                {(unseen.repos ?? []).join(", ") || "—"}). This is the generalisation check: does
                it work on code it has never seen?
              </p>
              <div className="mt-3 grid grid-cols-2 gap-2">
                <Metric
                  label="Pipeline accuracy"
                  value={pct(unseen.pipeline_all?.acc)}
                  hint={`n=${formatNumber(unseen.pipeline_all?.n ?? 0)}`}
                />
                <Metric
                  label="Grounded answers"
                  value={`${formatNumber(unseen.pipeline_grounded ?? 0)}/${formatNumber(unseen.pipeline_all?.n ?? 0)}`}
                  hint="every answer cited verifiable evidence"
                />
                <Metric
                  label="Avg tokens sent"
                  value={
                    unseen.pipeline_all?.n
                      ? formatNumber(Math.round((unseen.pipeline_total_sent ?? 0) / unseen.pipeline_all.n))
                      : "—"
                  }
                  hint="per question, vs the whole repo"
                />
                <Metric
                  label="Symbol/module: base → tuned"
                  value={`${pct(unseen.base_symbol_module?.acc)} → ${pct(unseen.tuned_symbol_module_same_rows?.acc)}`}
                  hint={`same ${formatNumber(unseen.tuned_symbol_module_same_rows?.n ?? 0)} rows`}
                />
              </div>
              {unseen.pipeline_by_kind && (
                <ul className="mt-3 space-y-1">
                  {Object.entries(unseen.pipeline_by_kind)
                    .sort((a, b) => (a[1]?.acc ?? 0) - (b[1]?.acc ?? 0))
                    .map(([kind, row]) => (
                      <li key={kind} className="flex items-center gap-2 text-[11px]">
                        <span className="w-24 shrink-0 font-mono capitalize text-clavicule-muted">{kind}</span>
                        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-clavicule-void">
                          <div
                            className="h-full rounded-full bg-clavicule-gold/70"
                            style={{ width: `${Math.max(4, Number(row.acc ?? 0) * 100)}%` }}
                          />
                        </div>
                        <span className="w-24 shrink-0 text-right text-clavicule-subtle">
                          {pct(row.acc)} · n={row.n}
                        </span>
                      </li>
                    ))}
                </ul>
              )}
              <p className="mt-2 text-[10px] text-clavicule-subtle">
                Weakest on unseen “overview” questions — reported as-is; overview answers depend
                on README quality in the target repo.
              </p>
            </div>

            <div className="cv-card space-y-3 p-4 sm:p-5">
              <div>
                <div className="cv-kicker text-[9px]">Live probe</div>
                <p className="mt-1 text-[11px] leading-relaxed text-clavicule-subtle">
                  Fresh questions against live repositories, scored the same way.
                </p>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <Metric label="Live path accuracy" value={pct(live.path_acc_live)} hint={`n=${formatNumber(live.n ?? 0)}`} />
                <Metric label="Invented facts" value={formatNumber(live.invented ?? 0)} hint={live.seconds ? `${live.seconds}s eval` : undefined} />
              </div>
              <p className="text-[11px] leading-relaxed text-clavicule-muted">
                One invented fact in the live probe is tracked, not hidden. Deterministic routes
                (commands, structure, impact, authorship, file display) bypass the model entirely
                and cannot invent — they either read the manifest/call graph or refuse.
              </p>
            </div>
          </div>

          <div className="cv-card p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="cv-kicker text-[9px]">Answer mode</div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {MODES.map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setMode(item.id)}
                      title={item.hint}
                      className={`cv-tab px-3 text-xs ${mode === item.id ? "is-active" : ""}`}
                      aria-pressed={mode === item.id}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
              </div>
              <div className="text-right text-[11px] text-clavicule-subtle">
                <div className="font-mono uppercase tracking-[0.12em]">
                  {mode === "direct" ? "Local SLM" : "Connected LLM"}
                </div>
                <div className="mt-1 max-w-sm">{MODES.find((item) => item.id === mode)?.hint}</div>
              </div>
            </div>

            {!modelOnline && (
              <p className="mt-3 rounded-lg border border-clavicule-line bg-clavicule-void/50 px-3 py-2 text-[11px] text-clavicule-muted">
                Ollama is not reachable from the backend. Deterministic routes still answer; model
                answers will return an error event.
              </p>
            )}
            {mode !== "direct" && !llmConnected && (
              <p className="mt-3 rounded-lg border border-clavicule-line bg-clavicule-void/50 px-3 py-2 text-[11px] text-clavicule-muted">
                No larger model is connected, so Connected LLM mode will stop at the
                configuration step.{" "}
                <button
                  type="button"
                  onClick={() => setTab("connect")}
                  className="font-medium text-clavicule-gold underline-offset-2 hover:underline"
                >
                  Connect one
                </button>
                .
              </p>
            )}
          </div>

          {!state?.indexed && (
            <div className="cv-empty-state space-y-3 p-5 text-sm">
              <p className="font-medium text-clavicule-ivory">
                {indexing ? "Indexing the repository…" : "This workspace is not indexed yet."}
              </p>
              <p className="text-xs text-clavicule-muted">
                SynthLM builds a local tree-sitter + BM25 index of the project files. It reads the
                workspace the platform already extracted, so there is nothing to re-upload.
              </p>
              {!indexing && (
                <button
                  type="button"
                  onClick={() => void runIndex(false)}
                  className="cv-button cv-button-primary min-h-9 text-xs"
                >
                  <ScanLine className="h-3.5 w-3.5" />
                  Index now
                </button>
              )}
            </div>
          )}

          {state?.indexed && (
            <div className="space-y-4">
              {turns.length === 0 && (
                <div className="cv-empty-state space-y-4 p-5 sm:p-6">
                  <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl border border-clavicule-gold/25 bg-clavicule-gold/10">
                    <Sparkles className="h-5 w-5 text-clavicule-gold" />
                  </div>
                  <div className="text-center">
                    <h3 className="text-sm font-semibold text-clavicule-ivory">
                      Ask {projectName} a question
                    </h3>
                    <p className="mx-auto mt-1 max-w-lg text-xs leading-relaxed text-clavicule-muted">
                      Every factual claim must carry a verified citation. If the answer is not in the
                      index, SynthLM says <span className="font-mono">NOT_IN_CONTEXT</span> instead of
                      guessing.
                    </p>
                  </div>
                  <div className="flex flex-wrap justify-center gap-2">
                    {STARTERS.map((starter) => (
                      <button
                        key={starter}
                        type="button"
                        onClick={() => void send(starter)}
                        className="cv-button cv-button-secondary min-h-9 px-3 text-[11px]"
                      >
                        {starter}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {turns.map((turn) =>
                turn.role === "user" ? (
                  <div key={turn.id} className="flex justify-end">
                    <div className="v2-msg-user max-w-2xl rounded-xl border border-clavicule-gold/25 bg-clavicule-gold/10 px-4 py-3 text-sm text-clavicule-ivory">
                      {turn.content}
                    </div>
                  </div>
                ) : (
                  <article key={turn.id} className={`cv-panel cv-view-enter v2-msg-assistant space-y-3 p-4 sm:p-5${turn.streaming ? " v2-glow-border" : ""}`}>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="cv-kicker text-[9px]">Answer</span>
                      {turn.intent && (
                        <span className="font-mono text-[10px] uppercase tracking-[0.1em] text-clavicule-subtle">
                          {turn.intent}
                        </span>
                      )}
                      {turn.mode && (
                        <StatusPill tone="neutral">
                          {turn.mode === "deterministic" ? "0-token route" : turn.mode}
                        </StatusPill>
                      )}
                      {turn.grounded === true && (
                        <StatusPill tone="success">
                          <ShieldCheck className="h-3 w-3" /> Grounded
                        </StatusPill>
                      )}
                      {turn.grounded === false && (
                        <StatusPill tone="danger">
                          <ShieldAlert className="h-3 w-3" /> Unverified
                        </StatusPill>
                      )}
                      {turn.streaming && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-clavicule-muted">
                          <Loader2 className="h-3 w-3 animate-spin" /> thinking
                        </span>
                      )}
                      <span className="ml-auto flex flex-wrap items-center gap-3 text-[10px] text-clavicule-subtle">
                        {turn.sentTokens !== undefined && (
                          <span title="Prompt tokens sent to the model">
                            context {formatNumber(turn.sentTokens)}
                          </span>
                        )}
                        {turn.promptTokens !== undefined && (
                          <span>model {formatNumber(turn.promptTokens)} tok</span>
                        )}
                        {turn.ratio != null && <span>{turn.ratio}× smaller than repo</span>}
                        {turn.slmCalls !== undefined && <span>{turn.slmCalls} SLM call(s)</span>}
                        {turn.model && <span className="font-mono">{turn.model}</span>}
                      </span>
                    </div>

                    {turn.error && (
                      <div role="alert" className="cv-error-state p-3 text-xs">
                        <div className="flex items-start gap-2">
                          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                          <span>{turn.error}</span>
                        </div>
                        {turn.error.toLowerCase().includes("connect") && (
                          <button
                            type="button"
                            onClick={() => setTab("connect")}
                            className="cv-button cv-button-secondary mt-2 min-h-8 text-[11px]"
                          >
                            <Plug className="h-3 w-3" /> Open connect
                          </button>
                        )}
                      </div>
                    )}

                    {turn.answer ? (
                      <AnswerBody text={turn.answer} live={turn.streaming} />
                    ) : (
                      !turn.error &&
                      turn.streaming && (
                        <p className="text-xs text-clavicule-muted">Retrieving evidence…</p>
                      )
                    )}

                    {turn.steps.length > 0 && (
                      <details
                        open={turn.steps.some((step) => step.kind === "ask" || step.kind === "slm")}
                        className="rounded-lg border border-clavicule-line bg-clavicule-void/40 p-3"
                      >
                        <summary className="cursor-pointer text-[11px] font-medium text-clavicule-muted">
                          Conversation trace · {turn.steps.length} step(s)
                        </summary>
                        <ol className="mt-2 space-y-2">
                          {turn.steps.map((step) => (
                            <li key={step.id} className="border-l border-clavicule-line pl-3">
                              <div className="font-mono text-[10px] uppercase tracking-[0.08em] text-clavicule-gold">
                                {step.label}
                              </div>
                              {step.detail && (
                                <pre className="mt-1 whitespace-pre-wrap font-sans text-[11px] leading-relaxed text-clavicule-muted">
                                  {step.detail}
                                </pre>
                              )}
                              {step.citations && step.citations.length > 0 && (
                                <div className="mt-1 flex flex-wrap gap-1">
                                  {step.citations.map((citation, index) => (
                                    <CitationChip
                                      key={`${step.id}-${index}`}
                                      citation={citation}
                                      onOpenSource={onOpenSource}
                                    />
                                  ))}
                                </div>
                              )}
                            </li>
                          ))}
                        </ol>
                      </details>
                    )}

                    {turn.thinking && (
                      <details className="rounded-lg border border-clavicule-line bg-clavicule-void/40 p-3">
                        <summary className="cursor-pointer text-[11px] text-clavicule-muted">
                          Model reasoning
                        </summary>
                        <pre className="mt-2 whitespace-pre-wrap font-sans text-[11px] leading-relaxed text-clavicule-subtle">
                          {turn.thinking}
                        </pre>
                      </details>
                    )}

                    {turn.citations.length > 0 && (
                      <div className="border-t border-clavicule-line pt-3">
                        <div className="cv-kicker text-[9px]">Verified citations</div>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {turn.citations.map((citation, index) => (
                            <CitationChip
                              key={`${turn.id}-cite-${index}`}
                              citation={citation}
                              onOpenSource={onOpenSource}
                            />
                          ))}
                        </div>
                      </div>
                    )}

                    {turn.evidence.length > 0 && (
                      <details className="text-[11px] text-clavicule-muted">
                        <summary className="cursor-pointer">
                          Evidence retrieved ({turn.evidence.length})
                        </summary>
                        <ul className="mt-2 space-y-1">
                          {turn.evidence.map((item, index) => (
                            <li key={`${turn.id}-ev-${index}`} className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => onOpenSource(item.path, item.start)}
                                className="font-mono text-clavicule-violet hover:underline"
                              >
                                {item.path}:{item.start}-{item.end}
                              </button>
                              {item.score !== undefined && (
                                <span className="text-clavicule-subtle">
                                  score {item.score.toFixed(2)}
                                </span>
                              )}
                              {item.kind && (
                                <span className="text-clavicule-subtle">
                                  {item.kind}
                                  {item.name ? ` · ${item.name}` : ""}
                                </span>
                              )}
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}

                    <div className="flex flex-wrap items-center gap-2 border-t border-clavicule-line pt-3">
                      <button
                        type="button"
                        onClick={() => void requestHandoff(turn)}
                        disabled={!turn.answer || handoffBusy === turn.id}
                        className="cv-button cv-button-secondary min-h-8 text-[11px]"
                      >
                        {handoffBusy === turn.id ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <Wand2 className="h-3 w-3" />
                        )}
                        Handoff brief
                      </button>
                      {turn.answer && (
                        <button
                          type="button"
                          onClick={() => void copy(turn.answer, "Answer")}
                          className="cv-button cv-button-secondary min-h-8 text-[11px]"
                        >
                          <Copy className="h-3 w-3" />
                          Copy answer
                        </button>
                      )}
                    </div>

                    {turn.handoff && (
                      <div className="rounded-lg border border-clavicule-line bg-clavicule-void/50 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="cv-kicker text-[9px]">
                            Handoff brief · {formatNumber(turn.handoff.tokens)} tokens
                            {turn.handoff.saved_vs_repo !== undefined
                              ? ` · ${turn.handoff.saved_vs_repo}× smaller`
                              : ""}
                          </div>
                          <button
                            type="button"
                            onClick={() => void copy(turn.handoff?.markdown ?? "", "Handoff brief")}
                            className="cv-button cv-button-secondary min-h-7 text-[10px]"
                          >
                            <Copy className="h-3 w-3" />
                            Copy Markdown
                          </button>
                        </div>
                        <pre className="mt-2 max-h-56 overflow-auto whitespace-pre-wrap font-mono text-[10px] leading-relaxed text-clavicule-muted">
                          {turn.handoff.markdown}
                        </pre>
                      </div>
                    )}
                  </article>
                )
              )}
            </div>
          )}

          <form
            onSubmit={(event) => {
              event.preventDefault();
              void send(input);
            }}
            className="cv-card sticky bottom-4 flex flex-wrap items-center gap-2 p-3"
          >
            <input
              type="text"
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder={
                state?.indexed
                  ? "Ask about files, symbols, commands, impact…"
                  : "Index the repository first"
              }
              disabled={!state?.indexed || indexing}
              className="cv-input min-w-0 flex-1 px-3 py-2 text-sm"
              aria-label="Ask SynthLM a question"
            />
            {sending ? (
              <button
                type="button"
                onClick={stop}
                className="cv-button cv-button-secondary min-h-10 text-xs"
              >
                <Square className="h-3.5 w-3.5" />
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={!state?.indexed || !input.trim()}
                className="cv-button cv-button-primary min-h-10 text-xs"
              >
                <Send className="h-3.5 w-3.5" />
                Ask
              </button>
            )}
          </form>
        </section>
      )}

      {/* REPOSITORY */}
      {tab === "repository" && (
        <section className="cv-view-enter space-y-4">
          <div className="cv-card space-y-3 p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="cv-kicker text-[9px]">Workspace source</div>
                <div className="mt-1 text-sm font-semibold text-clavicule-ivory">{projectName}</div>
                <div className="mt-0.5 text-[11px] text-clavicule-muted">
                  {projectSourceType === "github"
                    ? projectSourceUrl ?? "GitHub repository"
                    : projectSourceType === "zip"
                      ? "Uploaded ZIP archive"
                      : "Built-in presentation repository"}
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                {projectSourceUrl && (
                  <a
                    href={projectSourceUrl}
                    target="_blank"
                    rel="noreferrer"
                    className="cv-button cv-button-secondary min-h-9 text-xs"
                  >
                    <ArrowUpRight className="h-3.5 w-3.5" />
                    Open source
                  </a>
                )}
                <button
                  type="button"
                  onClick={onImportRepository}
                  className="cv-button cv-button-primary min-h-9 text-xs"
                >
                  <Folder className="h-3.5 w-3.5" />
                  Import different repository
                </button>
              </div>
            </div>
            <p className="text-[11px] leading-relaxed text-clavicule-subtle">
              Import a GitHub link or ZIP through the main flow once. The analyzers and SynthLM then
              share the same extracted workspace — no second clone, no duplicate path handling.
            </p>
            <div className="rounded-lg border border-clavicule-line bg-clavicule-void/40 p-2 font-mono text-[10px] text-clavicule-subtle">
              {state?.root ?? "workspace root unavailable"}
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
            <div className="cv-card p-4 sm:p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="cv-kicker text-[9px]">Indexed files</div>
                  <div className="mt-1 text-sm font-semibold text-clavicule-ivory">
                    {formatNumber(tree?.files.length)} files
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => void annotate()}
                    disabled={annotating || !state?.indexed}
                    className="cv-button cv-button-secondary min-h-8 text-[11px]"
                  >
                    {annotating ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <ScanLine className="h-3 w-3" />
                    )}
                    Annotate folders
                  </button>
                  <button
                    type="button"
                    onClick={() => void runIndex(true)}
                    disabled={indexing}
                    className="cv-button cv-button-secondary min-h-8 text-[11px]"
                  >
                    <RefreshCw className={`h-3 w-3 ${indexing ? "animate-spin" : ""}`} />
                    Re-index
                  </button>
                </div>
              </div>

              {treeLoading && (
                <div className="mt-4 flex items-center gap-2 text-xs text-clavicule-muted">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading tree…
                </div>
              )}

              {!treeLoading && groups.length > 0 && (
                <div className="mt-4 max-h-[26rem] space-y-3 overflow-auto pr-1">
                  {groups.map((group) => (
                    <div key={group.name}>
                      <div className="flex items-center gap-2">
                        <Folder className="h-3.5 w-3.5 text-clavicule-gold" />
                        <span className="font-mono text-[11px] text-clavicule-ivory">
                          {group.name}
                        </span>
                        <span className="text-[10px] text-clavicule-subtle">
                          {group.files.length} file(s)
                        </span>
                      </div>
                      {tree?.notes[group.name] && (
                        <p className="mt-1 pl-5 text-[11px] leading-relaxed text-clavicule-muted">
                          {tree.notes[group.name]}
                        </p>
                      )}
                      <ul className="mt-1 space-y-0.5 pl-5">
                        {group.files.map((file) => (
                          <li key={file.rel}>
                            <button
                              type="button"
                              onClick={() => onOpenSource(file.rel, 1)}
                              className="group flex w-full items-center gap-2 rounded px-1 py-0.5 text-left hover:bg-clavicule-elevated/60"
                            >
                              <FileCode2 className="h-3 w-3 shrink-0 text-clavicule-violet" />
                              <span className="min-w-0 flex-1 truncate font-mono text-[11px] text-clavicule-muted group-hover:text-clavicule-ivory">
                                {file.rel}
                              </span>
                              <span className="shrink-0 text-[9px] text-clavicule-subtle">
                                {file.loc} loc
                                {file.symbols ? ` · ${file.symbols} sym` : ""}
                              </span>
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="space-y-4">
              <div className="cv-card p-4 sm:p-5">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <div className="cv-kicker text-[9px]">Detected commands</div>
                    <div className="mt-1 text-sm font-semibold text-clavicule-ivory">
                      Runbook
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      void copy(commands.map((command) => command.cmd).join("\n"), "Commands")
                    }
                    disabled={commands.length === 0}
                    className="cv-button cv-button-secondary min-h-8 text-[11px]"
                  >
                    <Copy className="h-3 w-3" />
                    Copy all
                  </button>
                </div>
                {commands.length === 0 ? (
                  <p className="mt-3 text-[11px] text-clavicule-muted">
                    No manifest detected. Ask a question instead; SynthLM will not invent a command.
                  </p>
                ) : (
                  <ul className="mt-3 space-y-2">
                    {commands.map((command, index) => (
                      <li
                        key={`${command.cmd}-${index}`}
                        className="rounded-lg border border-clavicule-line bg-clavicule-void/40 p-2.5"
                      >
                        <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.08em] text-clavicule-gold">
                          <Terminal className="h-3 w-3" />
                          {command.label}
                          {command.cwd ? <span className="text-clavicule-subtle">· {command.cwd}</span> : null}
                        </div>
                        <div className="mt-1 break-all font-mono text-[11px] text-clavicule-ivory">
                          {command.cmd}
                        </div>
                        {command.why && (
                          <div className="mt-0.5 text-[10px] text-clavicule-subtle">
                            {command.why}
                          </div>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div className="cv-card p-4 sm:p-5">
                <div className="cv-kicker text-[9px]">Languages</div>
                <div className="mt-2 space-y-1">
                  {Object.entries(stats?.languages ?? {})
                    .sort((a, b) => b[1] - a[1])
                    .slice(0, 8)
                    .map(([language, count]) => (
                      <div key={language} className="flex items-center gap-2 text-[11px]">
                        <span className="w-24 shrink-0 font-mono text-clavicule-muted">{language}</span>
                        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-clavicule-void">
                          <div
                            className="h-full rounded-full bg-clavicule-gold/70"
                            style={{
                              width: `${Math.max(
                                4,
                                (count / Math.max(1, stats?.files ?? 1)) * 100
                              )}%`,
                            }}
                          />
                        </div>
                        <span className="w-8 text-right text-clavicule-subtle">{count}</span>
                      </div>
                    ))}
                </div>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* MODEL */}
      {tab === "model" && (
        <section className="cv-view-enter space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="cv-card p-4 sm:p-5">
              <div className="cv-kicker text-[9px]">Local model</div>
              <div className="mt-2 flex items-center gap-2">
                <StatusPill tone={modelOnline ? "success" : "danger"}>
                  <Server className="h-3 w-3" />
                  {modelOnline ? "Ollama reachable" : "Ollama unreachable"}
                </StatusPill>
                <StatusPill tone={tagPresent ? "success" : "danger"}>
                  {tagPresent ? "synthlm tag present" : "synthlm tag missing"}
                </StatusPill>
              </div>
              <div className="mt-3 flex flex-wrap gap-1.5">
                {(state?.model?.models ?? []).map((model) => (
                  <span
                    key={model}
                    className="rounded border border-clavicule-line px-2 py-0.5 font-mono text-[10px] text-clavicule-muted"
                  >
                    {model}
                  </span>
                ))}
                {!modelOnline && (
                  <span className="text-[11px] text-clavicule-subtle">
                    Start Ollama and pull the model, then re-check.
                  </span>
                )}
              </div>
              <p className="mt-3 text-[11px] leading-relaxed text-clavicule-subtle">
                Answers use <span className="font-mono">synthlm</span>. Briefing mode uses{" "}
                <span className="font-mono">synthlm-base</span> when it is installed.
              </p>
            </div>

            <div className="cv-card p-4 sm:p-5">
              <div className="cv-kicker text-[9px]">Held-out evaluation</div>
              {report?.after ? (
                <div className="mt-3 grid grid-cols-2 gap-2">
                  <Metric
                    label="Path accuracy"
                    value={`${Math.round(Number(report.after.path_acc ?? 0) * 100)}%`}
                    hint={
                      report.before
                        ? `before ${Math.round(Number(report.before.path_acc ?? 0) * 100)}%`
                        : undefined
                    }
                  />
                  <Metric
                    label="Refusals"
                    value={`${Math.round(Number(report.after.refusal_acc ?? 0) * 100)}%`}
                    hint={
                      report.before
                        ? `before ${Math.round(Number(report.before.refusal_acc ?? 0) * 100)}%`
                        : undefined
                    }
                  />
                  <Metric
                    label="Command accuracy"
                    value={`${Math.round(Number(report.after.cmd_acc ?? 0) * 100)}%`}
                  />
                  <Metric label="Invented facts" value={formatNumber(Number(report.after.invented ?? 0))} />
                </div>
              ) : (
                <p className="mt-3 text-[11px] text-clavicule-muted">Loading evaluation data…</p>
              )}
              {report?.training && (
                <p className="mt-3 text-[11px] leading-relaxed text-clavicule-subtle">
                  {String(report.training.delivered ?? "synthlm")} · loss{" "}
                  {String(report.training.loss ?? "—")} ·{" "}
                  {String(report.training.labels ?? "repo-derived labels only")}
                </p>
              )}
            </div>
          </div>

          <div className="cv-card p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="cv-kicker text-[9px]">Self-test</div>
                <p className="mt-1 max-w-xl text-[11px] leading-relaxed text-clavicule-muted">
                  Runs 15 probe questions through the real pipeline: deterministic routes, Hinglish
                  guards, impact, structure, refusal and mixed questions. Needs Ollama for the model
                  routes; usually a couple of minutes.
                </p>
              </div>
              <button
                type="button"
                onClick={() => void runSelftest()}
                disabled={selftestBusy || !state?.indexed}
                className="cv-button cv-button-primary min-h-9 text-xs"
              >
                {selftestBusy ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Gauge className="h-3.5 w-3.5" />
                )}
                {selftestBusy ? "Running…" : "Run self-test"}
              </button>
            </div>

            {selftest && (
              <div className="mt-4 space-y-3">
                <div className="flex flex-wrap gap-2 text-[11px] text-clavicule-muted">
                  <StatusPill tone={selftest.grounded === selftest.total ? "success" : "neutral"}>
                    {selftest.grounded}/{selftest.total} grounded
                  </StatusPill>
                  <span>{formatNumber(selftest.total_sent)} sent tokens</span>
                  <span>{selftest.seconds}s</span>
                  <span>{formatNumber(selftest.repo_tokens)} repo tokens</span>
                </div>
                <div className="max-h-80 overflow-auto">
                  <table className="w-full border-collapse text-left text-[11px]">
                    <thead className="sticky top-0 bg-clavicule-panel">
                      <tr className="text-clavicule-subtle">
                        <th className="px-2 py-1 font-medium">Question</th>
                        <th className="px-2 py-1 font-medium">Intent</th>
                        <th className="px-2 py-1 font-medium">Mode</th>
                        <th className="px-2 py-1 font-medium">Grounded</th>
                        <th className="px-2 py-1 font-medium">ms</th>
                      </tr>
                    </thead>
                    <tbody>
                      {selftest.rows.map((row, index) => (
                        <tr key={index} className="border-t border-clavicule-line/60">
                          <td className="max-w-[22rem] px-2 py-1 text-clavicule-ivory">
                            <div className="truncate">{row.question}</div>
                            {row.first_line && (
                              <div className="truncate text-[10px] text-clavicule-subtle">
                                {row.first_line}
                              </div>
                            )}
                          </td>
                          <td className="px-2 py-1 font-mono text-clavicule-muted">{row.intent ?? "—"}</td>
                          <td className="px-2 py-1 text-clavicule-muted">{row.mode ?? "—"}</td>
                          <td className="px-2 py-1">
                            {row.grounded ? (
                              <span style={{ color: "var(--cv-success)" }}>yes</span>
                            ) : (
                              <span style={{ color: "var(--cv-danger)" }}>no</span>
                            )}
                          </td>
                          <td className="px-2 py-1 text-clavicule-subtle">{row.ms}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      {/* CONNECT LLM */}
      {tab === "connect" && (
        <section className="cv-view-enter grid gap-4 lg:grid-cols-[1.2fr_1fr]">
          <div className="cv-card space-y-4 p-4 sm:p-5">
            <div>
              <div className="cv-kicker text-[9px]">Connect your LLM</div>
              <p className="mt-1 text-[11px] leading-relaxed text-clavicule-muted">
                Connected LLM mode uses a larger model that you choose. synthLM still reads the
                repository and supplies verified evidence; the larger model never sees the whole repo.
              </p>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <label className="space-y-1 text-[11px] text-clavicule-muted">
                <span className="font-mono uppercase tracking-[0.08em]">Provider</span>
                <select
                  value={llmKind}
                  onChange={(event) => {
                    const kind = event.target.value as SynthLmLlmKind;
                    setLlmKind(kind);
                    setLlmBase(PROVIDER_DEFAULTS[kind]);
                    setDiscovered([]);
                  }}
                  className="cv-input px-3 py-2 text-sm"
                >
                  <option value="ollama">Ollama (local)</option>
                  <option value="openai">OpenAI-compatible</option>
                  <option value="anthropic">Anthropic</option>
                  <option value="subagent">OpenCode subagent packet</option>
                </select>
              </label>

              <label className="space-y-1 text-[11px] text-clavicule-muted">
                <span className="font-mono uppercase tracking-[0.08em]">Model</span>
                <input
                  type="text"
                  value={llmModel}
                  onChange={(event) => setLlmModel(event.target.value)}
                  placeholder={llmKind === "subagent" ? "coder" : "model name"}
                  className="cv-input px-3 py-2 font-mono text-sm"
                />
              </label>
            </div>

            {llmKind !== "subagent" && (
              <label className="block space-y-1 text-[11px] text-clavicule-muted">
                <span className="font-mono uppercase tracking-[0.08em]">Base URL</span>
                <input
                  type="text"
                  value={llmBase}
                  onChange={(event) => setLlmBase(event.target.value)}
                  className="cv-input px-3 py-2 font-mono text-sm"
                />
              </label>
            )}

            {llmKind !== "subagent" && (
              <label className="block space-y-1 text-[11px] text-clavicule-muted">
                <span className="font-mono uppercase tracking-[0.08em]">
                  API key {llmKind === "ollama" ? "(not needed)" : "(kept in backend memory only)"}
                </span>
                <input
                  type="password"
                  value={llmKey}
                  onChange={(event) => setLlmKey(event.target.value)}
                  placeholder={llmKind === "ollama" ? "—" : "sk-…"}
                  disabled={llmKind === "ollama"}
                  className="cv-input px-3 py-2 font-mono text-sm"
                />
              </label>
            )}

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void discover()}
                disabled={llmBusy || llmKind === "subagent"}
                className="cv-button cv-button-secondary min-h-9 text-xs"
              >
                {llmBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ScanLine className="h-3.5 w-3.5" />}
                Discover models
              </button>
              <button
                type="button"
                onClick={() => void connectLlm()}
                disabled={llmBusy || (!llmModel.trim() && llmKind !== "subagent")}
                className="cv-button cv-button-primary min-h-9 text-xs"
              >
                {llmBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <PlugZap className="h-3.5 w-3.5" />}
                Connect
              </button>
              <button
                type="button"
                onClick={() => void disconnectLlm()}
                disabled={llmBusy || !state?.llm}
                className="cv-button cv-button-secondary min-h-9 text-xs"
              >
                Disconnect
              </button>
            </div>

            {llmStatus && (
              <p className="rounded-lg border border-clavicule-line bg-clavicule-void/40 px-3 py-2 text-[11px] text-clavicule-muted">
                {llmStatus}
              </p>
            )}

            {discovered.length > 0 && (
              <div>
                <div className="cv-kicker text-[9px]">Available models</div>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {discovered.map((model) => (
                    <button
                      key={model}
                      type="button"
                      onClick={() => setLlmModel(model)}
                      className={`rounded border px-2 py-0.5 font-mono text-[10px] ${
                        llmModel === model
                          ? "border-clavicule-gold/40 bg-clavicule-gold/10 text-clavicule-gold"
                          : "border-clavicule-line text-clavicule-muted hover:text-clavicule-ivory"
                      }`}
                    >
                      {model}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="space-y-4">
            <div className="cv-card p-4 sm:p-5">
              <div className="cv-kicker text-[9px]">Current connection</div>
              {state?.llm ? (
                <div className="mt-2 space-y-1 text-[11px] text-clavicule-muted">
                  <div>
                    <span className="font-mono text-clavicule-ivory">{state.llm.kind}</span>
                    {" · "}
                    <span className="font-mono text-clavicule-ivory">{state.llm.model || "no model"}</span>
                  </div>
                  <div className="break-all font-mono text-[10px]">{state.llm.base_url || "packet mode"}</div>
                  <StatusPill tone="success">
                    <Check className="h-3 w-3" /> {state.llm.key_set ? "key set" : "no key needed"}
                  </StatusPill>
                </div>
              ) : (
                <p className="mt-2 text-[11px] text-clavicule-muted">
                  Nothing connected. Direct mode works without this.
                </p>
              )}
            </div>

            <div className="cv-card p-4 sm:p-5">
              <div className="cv-kicker text-[9px]">Local Ollama models</div>
              {llmModels.length === 0 ? (
                <p className="mt-2 text-[11px] text-clavicule-muted">
                  None reported. Start Ollama, or point the provider at another endpoint.
                </p>
              ) : (
                <ul className="mt-2 space-y-1">
                  {llmModels.map((model) => (
                    <li key={model.name} className="flex items-center justify-between gap-2 text-[11px]">
                      <button
                        type="button"
                        onClick={() => {
                          setLlmKind("ollama");
                          setLlmBase(PROVIDER_DEFAULTS.ollama);
                          setLlmModel(model.name);
                        }}
                        className="truncate font-mono text-clavicule-violet hover:underline"
                      >
                        {model.name}
                      </button>
                      <span className="shrink-0 text-[10px] text-clavicule-subtle">
                        {model.size_gb} GB
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="cv-card p-4 sm:p-5">
              <div className="cv-kicker text-[9px]">How the modes differ</div>
              <ul className="mt-2 space-y-2 text-[11px] leading-relaxed text-clavicule-muted">
                <li className="flex gap-2">
                  <ChevronRight className="mt-0.5 h-3 w-3 shrink-0 text-clavicule-gold" />
                  <span>
                    <span className="text-clavicule-ivory">Direct</span> — synthLM answers alone.
                    Commands, structure, impact and file display cost 0 model tokens.
                  </span>
                </li>
                <li className="flex gap-2">
                  <ChevronRight className="mt-0.5 h-3 w-3 shrink-0 text-clavicule-gold" />
                  <span>
                    <span className="text-clavicule-ivory">Connected LLM</span> — you prompt once;
                    your LLM asks synthLM sub-questions (up to 6), reads the cited answers, then
                    writes the final answer. The whole conversation stays visible in the trace.
                  </span>
                </li>
                <li className="flex gap-2">
                  <ChevronRight className="mt-0.5 h-3 w-3 shrink-0 text-clavicule-gold" />
                  <span>
                    <span className="text-clavicule-ivory">Subagent packet</span> — the backend
                    prepares a prompt packet for the OpenCode session instead of calling a provider.
                  </span>
                </li>
              </ul>
            </div>
          </div>
        </section>
      )}
    </div>
  );
};

const CitationChip: React.FC<{
  citation: SynthLmCitation;
  onOpenSource: (filePath: string, line?: number) => void;
}> = ({ citation, onOpenSource }) => {
  const label = `${citation.path}:${citation.line}${
    citation.end && citation.end !== citation.line ? `-${citation.end}` : ""
  }`;
  const tone = citation.ok
    ? { color: "var(--cv-violet)", borderColor: "var(--cv-line)" }
    : { color: "var(--cv-danger)", borderColor: "var(--cv-danger-line)" };
  return (
    <button
      type="button"
      onClick={() => citation.ok && onOpenSource(citation.path, citation.line)}
      title={citation.ok ? "Open in Source Explorer" : citation.reason || "Citation not verified"}
      className="inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px] hover:bg-clavicule-elevated/60"
      style={tone}
    >
      <FileCode2 className="h-2.5 w-2.5" />
      {label}
      {!citation.ok && <span className="uppercase">unverified</span>}
    </button>
  );
};
