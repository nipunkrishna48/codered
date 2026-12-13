import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Clock,
  FolderGit2,
  Github,
  Loader2,
  Play,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import type { Project } from "../types/api";
import { Logo } from "./Logo";

interface UploadPageProps {
  onBack: () => void;
  onProjectReady: (project: Project) => void;
  onTryDemo: () => void;
  isLoadingDemo: boolean;
}

const UPLOAD_LIMIT_BYTES = 50 * 1024 * 1024;
const UPLOAD_LIMIT_LABEL = "Maximum 50 MB";

const PIPELINE_STEPS = [
  { key: "extracting", label: "Extract & Validate Archive" },
  { key: "scanning", label: "Scan Repository Structure" },
  { key: "parsing", label: "Parse AST & Tree-sitter Symbols" },
  { key: "building_graph", label: "Construct Dependency & Call Graphs" },
  { key: "computing_metrics", label: "Calculate Centrality & Flows" },
];

export const UploadPage: React.FC<UploadPageProps> = ({
  onBack,
  onProjectReady,
  onTryDemo,
  isLoadingDemo,
}) => {
  const [tab, setTab] = useState<"zip" | "github">("zip");
  const [dragOver, setDragOver] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [detectedName, setDetectedName] = useState<string>("");
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [githubUrl, setGithubUrl] = useState("");
  const [githubBranch, setGithubBranch] = useState("");
  const [isProcessing, setIsProcessing] = useState(false);
  const [activeStage, setActiveStage] = useState<string>("");
  const [stageDetail, setStageDetail] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [recentProjects, setRecentProjects] = useState<Project[]>([]);
  const [recentProjectsError, setRecentProjectsError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api
      .listProjects()
      .then((list) => setRecentProjects(list.filter((p) => p.status === "completed").slice(0, 6)))
      .catch((err) =>
        setRecentProjectsError(
          err instanceof Error ? err.message : "Failed to load recent repositories."
        )
      );
  }, []);

  const handleDeleteProject = async (project: Project) => {
    if (!window.confirm(`Delete "${project.name}" and its extracted workspace? This cannot be undone.`)) {
      return;
    }
    try {
      await api.deleteProject(project.id);
      setRecentProjects((list) => list.filter((p) => p.id !== project.id));
    } catch (err) {
      setRecentProjectsError(
        err instanceof Error ? err.message : "Failed to delete repository."
      );
    }
  };

  const handleFilePick = useCallback((file: File | undefined | null) => {
    setError(null);
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".zip")) {
      setError("Only .zip repository archives are supported.");
      return;
    }
    if (file.size > UPLOAD_LIMIT_BYTES) {
      setError("Archive exceeds the 50 MB upload limit.");
      return;
    }
    setSelectedFile(file);
    setDetectedName(file.name.replace(/\.zip$/i, ""));
  }, []);

  const handleZipSubmit = async () => {
    if (!selectedFile) return;
    setError(null);
    setIsProcessing(true);
    setActiveStage("extracting");
    setStageDetail(`Uploading and extracting ${selectedFile.name}...`);
    setUploadProgress(0);

    try {
      const proj = await api.uploadZip(selectedFile, (pct) => {
        setUploadProgress(pct);
        if (pct === 100) {
          setActiveStage("parsing");
          setStageDetail(
            "Upload complete. The server is now extracting and analysing in this request — large repositories can take a minute or more."
          );
        }
      });
      setActiveStage("completed");
      onProjectReady(proj);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to analyse ZIP repository.");
      setIsProcessing(false);
    }
  };

  const handleGithubSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!githubUrl.trim()) {
      setError("Please enter a GitHub repository URL or owner/repo.");
      return;
    }
    setError(null);
    setIsProcessing(true);
    setActiveStage("extracting");
    setStageDetail(`Fetching archive for ${githubUrl.trim()}...`);

    try {
      const proj = await api.importGithub(githubUrl.trim(), githubBranch.trim() || undefined);
      setActiveStage("completed");
      onProjectReady(proj);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import GitHub repository.");
      setIsProcessing(false);
    }
  };

  const stageIdx = PIPELINE_STEPS.findIndex((s) => s.key === activeStage);

  return (
    <div className="cv-app cv-landing relative flex min-h-screen flex-col overflow-hidden">
      <div aria-hidden="true" className="cv-ambient-grid pointer-events-none absolute inset-x-0 top-0 h-96 opacity-40" />
      <header className="relative z-10 border-b border-clavicule-line/70 bg-clavicule-void/85">
        <div className="mx-auto flex min-h-[4.5rem] max-w-6xl items-center justify-between gap-4 px-5 sm:px-8">
          <div className="flex min-w-0 items-center gap-3 sm:gap-4">
            <button
              type="button"
              onClick={onBack}
              className="cv-icon-button"
              aria-label="Back to landing page"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
            <Logo size="sm" />
          </div>
          <button
            type="button"
            onClick={onTryDemo}
            disabled={isLoadingDemo || isProcessing}
            className="cv-button cv-button-secondary min-h-10 px-3 text-[11px] sm:px-4 sm:text-xs"
          >
            <Play className="h-3.5 w-3.5 text-clavicule-gold" />
            <span>{isLoadingDemo ? "Opening presentation..." : "Presentation mode"}</span>
          </button>
        </div>
      </header>

      <main className="relative z-10 mx-auto w-full max-w-5xl flex-1 px-5 py-10 sm:px-8 sm:py-14">
        <div className="mb-8 max-w-2xl">
          <span className="cv-kicker">Repository ingestion</span>
          <h1 className="cv-display mt-3 text-4xl leading-tight sm:text-5xl">
            Bring a codebase into view.
          </h1>
          <p className="mt-3 text-sm leading-7 text-clavicule-muted">
            Upload a ZIP archive or connect a public GitHub repository. Clavicule reads source statically and never executes it.
          </p>
        </div>

        {/* Method Tabs */}
        <div className="cv-tabs mb-5 inline-flex max-w-full gap-1 overflow-x-auto p-1" role="tablist" aria-label="Repository import method">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "zip"}
            onClick={() => {
              setTab("zip");
              setError(null);
            }}
            className={`cv-tab inline-flex items-center gap-2 whitespace-nowrap px-4 py-2 text-xs font-medium ${tab === "zip" ? "is-active" : ""}`}
          >
            <img src={`${import.meta.env.BASE_URL}icons/icon-zip-archive.png`} alt="" aria-hidden="true" draggable={false} className="h-6 w-6 object-contain" />
            ZIP archive
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "github"}
            onClick={() => {
              setTab("github");
              setError(null);
            }}
            className={`cv-tab inline-flex items-center gap-2 whitespace-nowrap px-4 py-2 text-xs font-medium ${tab === "github" ? "is-active" : ""}`}
          >
            <img src={`${import.meta.env.BASE_URL}icons/icon-public-github.png`} alt="" aria-hidden="true" draggable={false} className="h-6 w-6 object-contain" />
            Public GitHub
          </button>
        </div>

        {/* Main Card */}
        <div className="cv-card p-4 sm:p-6">
          {tab === "zip" ? (
            <div>
              <div
                role="button"
                tabIndex={0}
                aria-label={
                  selectedFile
                    ? `Selected file ${selectedFile.name}. Choose a different ZIP archive.`
                    : "Choose or drop a ZIP archive to import"
                }
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragOver(true);
                }}
                onDragLeave={() => setDragOver(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragOver(false);
                  handleFilePick(e.dataTransfer.files?.[0]);
                }}
                onClick={() => fileInputRef.current?.click()}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    fileInputRef.current?.click();
                  }
                }}
                className={`cv-drop-zone ${dragOver ? "is-active v2-shimmer" : ""}`}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".zip"
                  className="hidden"
                  onChange={(e) => handleFilePick(e.target.files?.[0])}
                />
                <img
                  src={`${import.meta.env.BASE_URL}icons/icon-zip-archive.png`}
                  alt=""
                  aria-hidden="true"
                  draggable={false}
                  className="mx-auto mb-4 h-24 w-24 object-contain"
                />
                {selectedFile ? (
                  <div>
                    <div className="break-all text-sm font-medium text-clavicule-ivory">{selectedFile.name}</div>
                    <div className="mt-1 font-mono text-xs text-clavicule-muted">
                      Repository: <span className="text-clavicule-gold">{detectedName}</span> •{" "}
                      {(selectedFile.size / 1024).toFixed(1)} KB
                    </div>
                  </div>
                ) : (
                  <div>
                    <div className="text-sm font-medium text-clavicule-ivory">
                      Drop your repository archive here
                    </div>
                    <div className="mt-2 text-xs text-clavicule-muted">
                      or browse for a <span className="font-mono text-clavicule-gold">.zip</span> file
                    </div>
                    <div className="mt-3 font-mono text-[10px] text-clavicule-subtle">
                      ZIP only · {UPLOAD_LIMIT_LABEL} · Common build and VCS folders are excluded
                    </div>
                  </div>
                )}
              </div>

              {selectedFile && (
                <div className="mt-5 flex flex-col items-start justify-between gap-4 border-t border-clavicule-line/60 pt-5 sm:flex-row sm:items-center">
                  <div className="flex items-center gap-2 text-xs text-clavicule-muted">
                    <ShieldCheck className="h-4 w-4 text-clavicule-gold" />
                    <span>Protected extraction · Static analysis only</span>
                  </div>
                  <button
                    type="button"
                    onClick={handleZipSubmit}
                    disabled={isProcessing}
                    onMouseMove={(event) => { const r = event.currentTarget.getBoundingClientRect(); event.currentTarget.style.transform = `translate(${(((event.clientX - r.left) / r.width - 0.5) * 10).toFixed(1)}px, ${(((event.clientY - r.top) / r.height - 0.5) * 8).toFixed(1)}px)`; }} onMouseLeave={(event) => { event.currentTarget.style.transform = ""; }}
                    className="cv-button cv-button-primary w-full sm:w-auto transition-transform duration-150"
                  >
                    {isProcessing && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                    <span>{isProcessing ? "Analyzing repository..." : "Start analysis"}</span>
                  </button>
                </div>
              )}
            </div>
          ) : (
            <form onSubmit={handleGithubSubmit} className="space-y-4">
              <div className="space-y-2">
                <label htmlFor="github-url" className="block text-xs font-medium text-clavicule-ivory">
                  Public GitHub repository
                </label>
                <input
                  id="github-url"
                  type="text"
                  value={githubUrl}
                  onChange={(e) => setGithubUrl(e.target.value)}
                  placeholder="https://github.com/owner/repository"
                  aria-invalid={Boolean(error)}
                  aria-describedby={error ? "import-error" : "github-url-hint"}
                  className="cv-input font-mono text-xs sm:text-sm"
                />
                <p id="github-url-hint" className="text-[11px] text-clavicule-subtle">
                  Enter a public repository URL or <span className="font-mono">owner/repository</span>.
                </p>
              </div>
              <div className="grid grid-cols-1 items-end gap-4 sm:grid-cols-[1fr_auto]">
                <div className="space-y-2">
                  <label htmlFor="github-branch" className="block text-xs font-medium text-clavicule-ivory">
                    Branch <span className="font-normal text-clavicule-subtle">optional</span>
                  </label>
                  <input
                    id="github-branch"
                    type="text"
                    value={githubBranch}
                    onChange={(e) => setGithubBranch(e.target.value)}
                    placeholder="Auto-detect default branch"
                    className="cv-input font-mono text-xs"
                  />
                </div>
                <button
                  type="submit"
                  disabled={isProcessing}
                  onMouseMove={(event) => { const r = event.currentTarget.getBoundingClientRect(); event.currentTarget.style.transform = `translate(${(((event.clientX - r.left) / r.width - 0.5) * 10).toFixed(1)}px, ${(((event.clientY - r.top) / r.height - 0.5) * 8).toFixed(1)}px)`; }} onMouseLeave={(event) => { event.currentTarget.style.transform = ""; }}
                  className="cv-button cv-button-primary w-full sm:w-auto transition-transform duration-150"
                >
                  {isProcessing && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  <span>{isProcessing ? "Importing repository..." : "Fetch and analyze"}</span>
                </button>
              </div>
            </form>
          )}

          {/* Progress Indicator */}
          {isProcessing && (
            <div className="mt-6 pt-6 border-t border-white/[0.06] space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-medium text-clavicule-gold">{stageDetail || "Processing repository..."}</span>
                {uploadProgress > 0 && uploadProgress < 100 && (
                  <span className="font-mono text-zinc-400">{uploadProgress}% uploaded</span>
                )}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
                {PIPELINE_STEPS.map((st, idx) => {
                  const done = activeStage === "completed" || (stageIdx > -1 && idx < stageIdx);
                  const active = st.key === activeStage;
                  return (
                    <div
                      key={st.key}
                      className={`p-2.5 rounded-lg border text-[11px] flex items-center gap-2 transition-all duration-300 ${
                        done
                          ? "bg-emerald-500/10 border-emerald-500/25 text-emerald-300"
                          : active
                          ? "v2-shimmer bg-violet-500/15 border-violet-500/40 text-violet-200 shadow-[0_0_18px_rgba(161,119,255,0.25)]"
                          : "bg-clavicule-obsidian border-white/[0.05] text-zinc-500"
                      }`}
                    >
                      {done ? (
                        <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                      ) : active ? (
                        <Loader2 className="w-3.5 h-3.5 shrink-0 animate-spin" />
                      ) : (
                        <span className="w-3.5 h-3.5 rounded-full border border-zinc-700 shrink-0" />
                      )}
                      <span className="truncate">{st.label}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Error Banner */}
          {error && (
            <div id="import-error" role="alert" className="cv-error-state mt-5 flex items-start gap-2.5 p-3.5 text-left text-xs">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-clavicule-danger" />
              <span>{error}</span>
            </div>
          )}
        </div>

        {/* Previously Analysed Repositories */}
        <section className="mt-10" aria-labelledby="recent-projects-title">
          <div className="mb-3 flex items-center gap-2">
            <div className="cv-kicker flex items-center gap-2 text-[10px]">
              <Clock className="w-3.5 h-3.5" />
              <h2 id="recent-projects-title">Recent repositories</h2>
            </div>
            {recentProjectsError && (
              <p role="alert" className="text-xs text-clavicule-danger">
                Unable to load recent repositories: {recentProjectsError}
              </p>
            )}
          </div>
          {recentProjects.length > 0 ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {recentProjects.map((p, idx) => (
                <div
                  key={p.id}
                  style={{ animationDelay: `${idx * 60}ms` }}
                  className="cv-panel cv-view-enter group flex items-start gap-1 p-4 transition-all duration-200 hover:-translate-y-0.5 hover:border-clavicule-violet/40 hover:shadow-[0_12px_28px_rgba(0,0,0,0.4)]"
                >
                  <button
                    type="button"
                    onClick={() => onProjectReady(p)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex min-w-0 items-center gap-2">
                        <FolderGit2 className="h-4 w-4 shrink-0 text-clavicule-gold" />
                        <span className="truncate text-xs font-medium text-clavicule-ivory transition-colors group-hover:text-clavicule-gold">
                          {p.name}
                        </span>
                      </div>
                      <span className="cv-badge shrink-0 text-[8px]">{p.source_type}</span>
                    </div>
                    <div className="mt-2 truncate font-mono text-[10px] text-clavicule-subtle">
                      {p.id}
                    </div>
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete ${p.name}`}
                    title="Delete project and workspace"
                    onClick={() => void handleDeleteProject(p)}
                    className="shrink-0 rounded p-1 text-clavicule-subtle transition-colors hover:text-red-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          ) : !recentProjectsError ? (
            <div className="cv-empty-state px-5 py-7 text-left">
              <p className="text-xs text-clavicule-ivory">No completed repositories yet.</p>
              <p className="mt-1 text-[11px] text-clavicule-subtle">
                Imported codebases that finish analysis will appear here.
              </p>
            </div>
          ) : null}
        </section>
      </main>
    </div>
  );
};
