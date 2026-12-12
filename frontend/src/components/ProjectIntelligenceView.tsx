import React, { useEffect, useState } from "react";
import {
  Activity,
  Box,
  CircleAlert,
  Code2,
  Database,
  FileCode2,
  GitBranch,
  Layers,
  Loader2,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { api } from "../api/client";
import type {
  ArchitectureFinding,
  ArchitectureReport,
  FrameworkDetection,
  Project,
  ProjectIntelligenceResponse,
} from "../types/api";

interface ProjectIntelligenceViewProps {
  project: Project;
}

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "success"; data: ProjectIntelligenceResponse };

const EmptyNotice: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <div className="cv-empty-state p-5 text-left text-xs">{children}</div>
);

const MetadataItem: React.FC<{
  label: string;
  children: React.ReactNode;
}> = ({ label, children }) => (
  <div className="min-w-0">
    <dt className="cv-kicker text-[9px]">{label}</dt>
    <dd className="mt-1 break-words font-mono text-xs text-clavicule-ivory">
      {children}
    </dd>
  </div>
);

const SectionHeading: React.FC<{
  id: string;
  icon: LucideIcon;
  title: string;
  description?: string;
}> = ({ id, icon: Icon, title, description }) => (
  <div className="mb-4 flex items-start gap-2.5">
    <Icon className="mt-0.5 h-4 w-4 shrink-0 text-clavicule-gold" aria-hidden="true" />
    <div>
      <h3 id={id} className="text-sm font-semibold text-clavicule-ivory">
        {title}
      </h3>
      {description && <p className="mt-1 text-xs text-clavicule-subtle">{description}</p>}
    </div>
  </div>
);

const MetricCard: React.FC<{
  label: string;
  value: string;
  detail: string;
}> = ({ label, value, detail }) => (
  <div className="cv-panel min-w-0 p-4">
    <div className="text-[10px] font-mono uppercase tracking-wider text-clavicule-subtle">
      {label}
    </div>
    <div className="mt-2 break-words font-mono text-lg font-semibold text-clavicule-ivory">
      {value}
    </div>
    <div className="mt-1 text-[11px] leading-relaxed text-clavicule-muted">{detail}</div>
  </div>
);

const FrameworkCard: React.FC<{ framework: FrameworkDetection }> = ({ framework }) => (
  <article className="cv-panel min-w-0 p-4">
    <div className="flex flex-wrap items-start justify-between gap-2">
      <div className="min-w-0">
        <h4 className="break-words text-sm font-medium text-clavicule-ivory">
          {framework.name}
        </h4>
        <p className="mt-1 text-[11px] capitalize text-clavicule-subtle">
          {framework.category}
        </p>
      </div>
      <span className="cv-badge shrink-0">
        {Math.round(framework.confidence * 100)}% confidence
      </span>
    </div>
    <div className="mt-3 border-t border-clavicule-line/50 pt-3">
      <div className="mb-1.5 text-[9px] font-mono uppercase tracking-wider text-clavicule-subtle">
        Evidence
      </div>
      {framework.evidence.length > 0 ? (
        <ul className="space-y-1.5">
          {framework.evidence.map((item, index) => (
            <li
              key={`${item}-${index}`}
              className="break-words font-mono text-[11px] text-clavicule-muted"
            >
              {item}
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-clavicule-subtle">No evidence details were returned.</p>
      )}
    </div>
  </article>
);

const NodeIdList: React.FC<{ items: string[]; emptyText: string }> = ({
  items,
  emptyText,
}) =>
  items.length > 0 ? (
    <ul className="space-y-1.5">
      {items.map((item) => (
        <li key={item} className="break-all font-mono text-[11px] text-clavicule-muted">
          {item}
        </li>
      ))}
    </ul>
  ) : (
    <p className="text-xs text-clavicule-subtle">{emptyText}</p>
  );

const FindingCard: React.FC<{ finding: ArchitectureFinding }> = ({ finding }) => (
  <article className="cv-panel min-w-0 p-4">
    <div className="flex flex-wrap items-center gap-2">
      <span className="cv-badge">{finding.severity}</span>
      <span className="font-mono text-[10px] text-clavicule-subtle">
        {finding.category}
      </span>
    </div>
    <h4 className="mt-2 text-sm font-medium text-clavicule-ivory">{finding.title}</h4>
    <p className="mt-1 text-xs leading-relaxed text-clavicule-muted">
      {finding.description}
    </p>
    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-clavicule-line/50 pt-3">
      <span className="font-mono text-[10px] text-clavicule-subtle">
        Confidence {finding.confidence.toFixed(2)}
      </span>
      {finding.affected_nodes.length > 0 && (
        <span className="text-[10px] text-clavicule-subtle">
          {finding.affected_nodes.length} affected node
          {finding.affected_nodes.length === 1 ? "" : "s"}
        </span>
      )}
    </div>
    {finding.affected_nodes.length > 0 && (
      <div className="mt-2 flex flex-wrap gap-1.5">
        {finding.affected_nodes.map((nodeId) => (
          <code
            key={nodeId}
            className="max-w-full break-all rounded border border-white/[0.08] bg-black/20 px-2 py-1 text-[10px] text-clavicule-muted"
          >
            {nodeId}
          </code>
        ))}
      </div>
    )}
    <details className="mt-3 border-t border-clavicule-line/50 pt-2">
      <summary className="cursor-pointer text-[10px] font-mono text-clavicule-violet">
        Finding evidence
      </summary>
      <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-words rounded-lg bg-black/20 p-3 text-[10px] leading-relaxed text-clavicule-muted">
        {JSON.stringify(finding.evidence, null, 2)}
      </pre>
    </details>
  </article>
);

const ArchitectureSection: React.FC<{ report: ArchitectureReport | null }> = ({
  report,
}) => {
  if (report === null) {
    return (
      <section className="cv-card p-5 sm:p-6" aria-labelledby="architecture-report-title">
        <SectionHeading
          id="architecture-report-title"
          icon={Layers}
          title="Architecture report"
          description="Module-level dependency analysis returned by Project Intelligence."
        />
        <EmptyNotice>
          No architecture report is available for this analysis. The backend returned
          <code className="mx-1 font-mono text-clavicule-gold">architecture: null</code>;
          consult diagnostics below for any related limitation.
        </EmptyNotice>
      </section>
    );
  }

  const nonViolationFindings = report.findings.filter(
    (finding) => finding.category !== "architectural_violation"
  );

  return (
    <section className="cv-card min-w-0 p-5 sm:p-6" aria-labelledby="architecture-report-title">
      <SectionHeading
        id="architecture-report-title"
        icon={Layers}
        title="Architecture report"
        description="Static module relationships and findings from the analyzed graph."
      />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <MetricCard
          label="Modules"
          value={report.total_modules.toLocaleString()}
          detail="Module nodes in the architecture report."
        />
        <MetricCard
          label="Dependencies"
          value={
            report.dependency_data_available
              ? report.total_dependencies.toLocaleString()
              : "Unavailable"
          }
          detail={
            report.dependency_data_available
              ? "Module-to-module dependency relationships."
              : `The backend marked dependency data unavailable (reported count: ${report.total_dependencies}).`
          }
        />
        <MetricCard
          label="Dependency data"
          value={report.dependency_data_available ? "Available" : "Unavailable"}
          detail="Availability flag returned by the architecture analyzer."
        />
      </div>

      <div className="mt-5 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="cv-panel min-w-0 p-4">
          <h4 className="mb-2 flex items-center gap-2 text-xs font-semibold text-clavicule-ivory">
            <GitBranch className="h-3.5 w-3.5 text-clavicule-violet" aria-hidden="true" />
            Circular dependency components
          </h4>
          {report.circular_dependencies.length > 0 ? (
            <ul className="space-y-2">
              {report.circular_dependencies.map((component, index) => (
                <li
                  key={`${component.join("-")}-${index}`}
                  className="rounded-lg border border-white/[0.06] bg-black/15 p-2.5"
                >
                  <div className="mb-1 text-[9px] font-mono uppercase text-clavicule-subtle">
                    Strongly connected module component
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {component.map((moduleId) => (
                      <code
                        key={moduleId}
                        className="max-w-full break-all rounded bg-clavicule-elevated/60 px-1.5 py-1 text-[10px] text-clavicule-muted"
                      >
                        {moduleId}
                      </code>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-xs text-clavicule-subtle">
              {report.dependency_data_available
                ? "No circular dependency components were reported."
                : "Cycle analysis is unavailable because dependency data was not available."}
            </p>
          )}
        </div>

        <div className="cv-panel min-w-0 p-4">
          <h4 className="mb-2 flex items-center gap-2 text-xs font-semibold text-clavicule-ivory">
            <Code2 className="h-3.5 w-3.5 text-clavicule-gold" aria-hidden="true" />
            Highly coupled modules
          </h4>
          <NodeIdList
            items={report.highly_coupled_modules}
            emptyText={
              report.dependency_data_available
                ? "No highly coupled modules were reported."
                : "Coupling was not assessed because dependency data was unavailable."
            }
          />
        </div>

        <div className="cv-panel min-w-0 p-4">
          <h4 className="mb-2 flex items-center gap-2 text-xs font-semibold text-clavicule-ivory">
            <Box className="h-3.5 w-3.5 text-clavicule-info" aria-hidden="true" />
            Isolated modules
          </h4>
          <NodeIdList
            items={report.isolated_modules}
            emptyText={
              report.dependency_data_available
                ? "No isolated modules were reported."
                : "Isolation was not assessed because dependency data was unavailable."
            }
          />
        </div>

        <div className="cv-panel min-w-0 p-4">
          <h4 className="mb-2 flex items-center gap-2 text-xs font-semibold text-clavicule-ivory">
            <ShieldAlert className="h-3.5 w-3.5 text-clavicule-danger" aria-hidden="true" />
            Architectural violations
          </h4>
          {report.architectural_violations.length > 0 ? (
            <div className="space-y-2">
              {report.architectural_violations.map((finding) => (
                <FindingCard key={finding.finding_id} finding={finding} />
              ))}
            </div>
          ) : (
            <p className="text-xs text-clavicule-subtle">
              {report.dependency_data_available
                ? "No architectural violations were returned."
                : "No violations were returned; dependency data is unavailable, so a complete assessment cannot be inferred."}
            </p>
          )}
        </div>
      </div>

      <div className="mt-5">
        <h4 className="mb-3 flex items-center gap-2 text-xs font-semibold text-clavicule-ivory">
          <Activity className="h-3.5 w-3.5 text-clavicule-violet" aria-hidden="true" />
          Other architecture findings
        </h4>
        {nonViolationFindings.length > 0 ? (
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
            {nonViolationFindings.map((finding) => (
              <FindingCard key={finding.finding_id} finding={finding} />
            ))}
          </div>
        ) : (
          <EmptyNotice>
            {report.dependency_data_available
              ? "No additional architecture findings were reported."
              : "No additional findings were returned; dependency analysis may be incomplete."}
          </EmptyNotice>
        )}
      </div>
    </section>
  );
};

const ProjectIntelligenceContent: React.FC<{
  project: Project;
  data: ProjectIntelligenceResponse;
}> = ({ project, data }) => {
  const sourceDiagnosticEntries = Object.entries(data.sourceDiagnosticCounts).sort(
    ([left], [right]) => left.localeCompare(right)
  );
  const dependencyOriginEntries = Object.entries(data.dependencyOrigins).sort(
    ([left], [right]) => left.localeCompare(right)
  );
  const manifestHashEntries = Object.entries(data.manifestHashes).sort(
    ([left], [right]) => left.localeCompare(right)
  );
  return (
    <div className="mx-auto max-w-7xl space-y-5 p-4 sm:space-y-6 sm:p-6">
      <header className="flex flex-col justify-between gap-4 border-b border-clavicule-line/60 pb-5 sm:flex-row sm:items-end">
        <div className="min-w-0">
          <div className="cv-kicker">Project intelligence</div>
          <h2 className="mt-1 text-xl font-semibold text-clavicule-ivory sm:text-2xl">
            Frameworks, manifests &amp; architecture
          </h2>
          <p className="mt-2 max-w-2xl text-xs leading-relaxed text-clavicule-muted">
            Backend analysis results for{" "}
            <span className="font-mono text-clavicule-ivory">{project.name}</span>.
            Detection evidence and architecture findings reflect the current analyzed
            snapshot.
          </p>
        </div>
        <span
          className={`cv-badge self-start sm:self-auto ${
            data.analysisStatus === "partial"
              ? "border-clavicule-gold/40 text-clavicule-gold"
              : "border-clavicule-success/40 text-clavicule-success"
          }`}
        >
          {data.analysisStatus === "partial" ? "Partial analysis" : "Analysis completed"}
        </span>
      </header>

      <section className="cv-card min-w-0 p-5 sm:p-6" aria-labelledby="workspace-analysis-title">
        <SectionHeading
          id="workspace-analysis-title"
          icon={Database}
          title="Workspace analysis"
          description="Active workspace identity and analysis provenance."
        />
        <dl className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2 xl:grid-cols-3">
          <MetadataItem label="Project">{project.name}</MetadataItem>
          <MetadataItem label="Project ID">{project.id}</MetadataItem>
          <MetadataItem label="Source type">{project.source_type}</MetadataItem>
          <MetadataItem label="Project status">{project.status}</MetadataItem>
          <MetadataItem label="Projection">{data.projection}</MetadataItem>
          <MetadataItem label="Source snapshot">{data.sourceSnapshotId}</MetadataItem>
          <MetadataItem label="Manifests with hashes">
            {manifestHashEntries.length.toLocaleString()}
          </MetadataItem>
          <MetadataItem label="Framework detections">
            {data.frameworks.length.toLocaleString()}
          </MetadataItem>
        </dl>
      </section>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <section className="cv-card min-w-0 p-5 sm:p-6" aria-labelledby="framework-detection-title">
          <SectionHeading
            id="framework-detection-title"
            icon={Code2}
            title="Framework detection"
            description="Adapter matches with backend-provided confidence and evidence."
          />
          {data.frameworks.length > 0 ? (
            <div className="grid grid-cols-1 gap-3">
              {data.frameworks.map((framework, index) => (
                <FrameworkCard
                  key={`${framework.name}-${index}`}
                  framework={framework}
                />
              ))}
            </div>
          ) : (
            <EmptyNotice>
              No framework detections were returned for this workspace.
            </EmptyNotice>
          )}
        </section>

        <section className="cv-card min-w-0 p-5 sm:p-6" aria-labelledby="manifest-results-title">
          <SectionHeading
            id="manifest-results-title"
            icon={FileCode2}
            title="Manifest scanning"
            description="Supported manifest records and their analyzed file hashes."
          />
          {data.manifests.length > 0 ? (
            <ul className="space-y-2">
              {data.manifests.map((manifest) => {
                return (
                  <li
                    key={manifest.file}
                    className="cv-panel min-w-0 p-3"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <code className="break-all text-xs text-clavicule-ivory">
                        {manifest.file}
                      </code>
                      <span className="cv-badge">{manifest.kind}</span>
                    </div>
                    <div className="mt-2 text-[11px] text-clavicule-muted">
                      {manifest.name ?? "No manifest name was provided."}
                    </div>
                  </li>
                );
              })}
            </ul>
          ) : (
            <EmptyNotice>
              No supported manifest records were returned for this workspace.
            </EmptyNotice>
          )}
        </section>
      </div>

      <ArchitectureSection report={data.architecture} />

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <section className="cv-card min-w-0 p-5 sm:p-6" aria-labelledby="diagnostics-title">
          <SectionHeading
            id="diagnostics-title"
            icon={CircleAlert}
            title="Diagnostics"
            description="Project Intelligence diagnostics and source-analysis diagnostic counts."
          />
          <div className="space-y-4">
            <div>
              <h4 className="mb-2 text-[10px] font-mono uppercase tracking-wider text-clavicule-subtle">
                Intelligence diagnostics
              </h4>
              {data.diagnostics.length > 0 ? (
                <ul className="space-y-2">
                  {data.diagnostics.map((diagnostic, index) => (
                    <li
                      key={`${diagnostic.code}-${diagnostic.file ?? "workspace"}-${index}`}
                      className="cv-panel flex min-w-0 flex-wrap items-center justify-between gap-2 p-3"
                    >
                      <span className="font-mono text-xs text-clavicule-gold">
                        {diagnostic.code}
                      </span>
                      {diagnostic.file && (
                        <code className="break-all text-[10px] text-clavicule-muted">
                          {diagnostic.file}
                        </code>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-clavicule-subtle">
                  No Project Intelligence diagnostics were reported.
                </p>
              )}
            </div>

            <div className="border-t border-clavicule-line/50 pt-4">
              <h4 className="mb-2 text-[10px] font-mono uppercase tracking-wider text-clavicule-subtle">
                Source-analysis diagnostic counts
              </h4>
              {sourceDiagnosticEntries.length > 0 ? (
                <ul className="space-y-1.5">
                  {sourceDiagnosticEntries.map(([code, count]) => (
                    <li
                      key={code}
                      className="flex flex-wrap justify-between gap-2 text-xs"
                    >
                      <code className="break-all text-clavicule-muted">{code}</code>
                      <span className="font-mono text-clavicule-ivory">
                        {count.toLocaleString()}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-clavicule-subtle">
                  No source-analysis diagnostic counts were returned.
                </p>
              )}
            </div>
          </div>
        </section>

        <section className="cv-card min-w-0 p-5 sm:p-6" aria-labelledby="dependency-origins-title">
          <SectionHeading
            id="dependency-origins-title"
            icon={GitBranch}
            title="Dependency information"
            description="Derived dependency edges mapped to their canonical source edge IDs."
          />
          {dependencyOriginEntries.length > 0 ? (
            <>
              <p className="mb-3 text-xs text-clavicule-muted">
                {dependencyOriginEntries.length.toLocaleString()} derived dependency
                origin record{dependencyOriginEntries.length === 1 ? "" : "s"} returned.
              </p>
              <details className="cv-panel p-3">
                <summary className="cursor-pointer text-xs text-clavicule-violet">
                  Inspect dependency origins
                </summary>
                <ul className="mt-3 max-h-80 space-y-2 overflow-y-auto">
                  {dependencyOriginEntries.map(([derivedEdgeId, sourceEdgeIds]) => (
                    <li
                      key={derivedEdgeId}
                      className="border-t border-clavicule-line/40 pt-2 first:border-0 first:pt-0"
                    >
                      <code className="block break-all text-[10px] text-clavicule-ivory">
                        {derivedEdgeId}
                      </code>
                      <div className="mt-1 text-[9px] font-mono uppercase text-clavicule-subtle">
                        Source edge IDs
                      </div>
                      {sourceEdgeIds.length > 0 ? (
                        <ul className="mt-1 space-y-1">
                          {sourceEdgeIds.map((sourceEdgeId) => (
                            <li
                              key={sourceEdgeId}
                              className="break-all font-mono text-[10px] text-clavicule-muted"
                            >
                              {sourceEdgeId}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="mt-1 text-[10px] text-clavicule-subtle">
                          No source edge IDs were listed.
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              </details>
            </>
          ) : (
            <EmptyNotice>
              No derived dependency-origin records were returned.
            </EmptyNotice>
          )}

        </section>
      </div>

      <section className="cv-card min-w-0 p-5 sm:p-6" aria-labelledby="manifest-hashes-title">
        <SectionHeading
          id="manifest-hashes-title"
          icon={Database}
          title="Manifest hashes"
          description="SHA-256 values returned by the backend for analyzed manifest files."
        />
        {manifestHashEntries.length > 0 ? (
          <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {manifestHashEntries.map(([path, hash]) => (
              <li key={path} className="cv-panel min-w-0 p-3">
                <code className="block break-all text-[10px] text-clavicule-muted">
                  {path}
                </code>
                <code className="mt-1 block break-all text-[10px] text-clavicule-ivory">
                  {hash}
                </code>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyNotice>No manifest hashes were returned.</EmptyNotice>
        )}
      </section>
    </div>
  );
};

export const ProjectIntelligenceView: React.FC<ProjectIntelligenceViewProps> = ({
  project,
}) => {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let active = true;
    setState({ status: "loading" });

    api
      .getIntelligence(project.id)
      .then((data) => {
        if (active) setState({ status: "success", data });
      })
      .catch((error: unknown) => {
        if (!active) return;
        setState({
          status: "error",
          message:
            error instanceof Error
              ? error.message
              : "Unable to load Project Intelligence.",
        });
      });

    return () => {
      active = false;
    };
  }, [project.id, attempt]);

  if (state.status === "loading") {
    return (
      <div className="mx-auto max-w-7xl p-4 sm:p-6">
        <div role="status" className="cv-loading-state flex-col">
          <Loader2 className="h-6 w-6 animate-spin text-clavicule-gold" aria-hidden="true" />
          <span className="text-xs">Loading Project Intelligence...</span>
        </div>
      </div>
    );
  }

  if (state.status === "error") {
    return (
      <div className="mx-auto max-w-3xl p-4 sm:p-6">
        <div role="alert" className="cv-error-state space-y-3">
          <CircleAlert className="mx-auto h-5 w-5" aria-hidden="true" />
          <div>
            <h2 className="text-sm font-semibold">Project Intelligence unavailable</h2>
            <p className="mt-1 break-words text-xs">{state.message}</p>
          </div>
          <button
            type="button"
            className="cv-button cv-button-secondary mx-auto min-h-9 px-3 py-1.5 text-xs"
            onClick={() => setAttempt((current) => current + 1)}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Retry
          </button>
        </div>
      </div>
    );
  }

  return <ProjectIntelligenceContent project={project} data={state.data} />;
};
