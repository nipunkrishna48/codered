import type {
  AnalysisBundle,
  AnalysisSummary,
  ExecutionFlowResponse,
  FileContentResponse,
  FileTreeNode,
  GraphData,
  ImpactReport,
  Project,
  ProjectIntelligenceResponse,
  SearchResult,
  SynthLmCheck,
  SynthLmChatRequest,
  SynthLmDiscoverResult,
  SynthLmHandoff,
  SynthLmIndexState,
  SynthLmLlmConfigResult,
  SynthLmLlmKind,
  SynthLmLlmModels,
  SynthLmReport,
  SynthLmSelftest,
  SynthLmStreamEvent,
  SynthLmTree,
  TraversalOptions,
  TraversalResponse,
  WorkflowSummary,
} from "../types/api";
import { apiRequestUrl } from "./config";

export type ApiErrorKind = "http" | "network" | "timeout" | "response" | "aborted";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly kind: ApiErrorKind,
    readonly status?: number
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function getErrorMessage(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    return typeof detail === "string"
      ? detail
      : JSON.stringify(detail) ?? String(detail);
  }
  if (body && typeof body === "object" && "message" in body) {
    const message = (body as { message: unknown }).message;
    if (typeof message === "string") return message;
  }
  return fallback;
}

function getHttpError(
  status: number,
  responseText: string,
  fallback = `Request failed (${status})`
): ApiError {
  let body: unknown;
  try {
    body = JSON.parse(responseText);
  } catch {
    body = undefined;
  }
  return new ApiError(
    getErrorMessage(body, fallback),
    "http",
    status
  );
}

// Optional shared-secret token for backends started with CODERED_API_TOKEN.
// Empty in normal local/demo use, where the backend gate is disabled.
const API_TOKEN = ((import.meta.env.VITE_API_TOKEN as string | undefined) ?? "").trim();

function withAuthHeaders(init?: RequestInit): RequestInit {
  if (!API_TOKEN) return init ?? {};
  const headers = new Headers(init?.headers);
  headers.set("Authorization", `Bearer ${API_TOKEN}`);
  return { ...init, headers };
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {  let res: Response;
  try {
    res = await fetch(apiRequestUrl(url), withAuthHeaders(init));
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("Request was aborted.", "aborted");
    }
    throw new ApiError("Network error while contacting the backend.", "network");
  }

  if (!res.ok) {
    let responseText = "";
    try {
      responseText = await res.text();
    } catch {
      // Retain the HTTP status when an error response body cannot be read.
    }
    throw getHttpError(res.status, responseText);
  }

  try {
    return (await res.json()) as T;
  } catch {
    throw new ApiError(
      "Backend returned an invalid JSON response.",
      "response",
      res.status
    );
  }
}

/** Read an NDJSON response line by line so answer tokens render as they arrive. */
async function streamNdjson(
  url: string,
  body: unknown,
  onEvent: (event: SynthLmStreamEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(apiRequestUrl(url), withAuthHeaders({
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    }));
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("Request was aborted.", "aborted");
    }
    throw new ApiError("Network error while contacting the backend.", "network");
  }

  if (!res.ok) {
    let responseText = "";
    try {
      responseText = await res.text();
    } catch {
      // Keep the HTTP status even when the error body cannot be read.
    }
    throw getHttpError(res.status, responseText);
  }

  const emit = (line: string) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    try {
      onEvent(JSON.parse(trimmed) as SynthLmStreamEvent);
    } catch {
      throw new ApiError("SynthLM stream returned a malformed event.", "response");
    }
  };

  if (!res.body) {
    emit(await res.text());
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let index = buffer.indexOf("\n");
      while (index >= 0) {
        emit(buffer.slice(0, index));
        buffer = buffer.slice(index + 1);
        index = buffer.indexOf("\n");
      }
    }
    buffer += decoder.decode();
    emit(buffer);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("Request was aborted.", "aborted");
    }
    throw error;
  } finally {
    reader.releaseLock();
  }
}

const IS_LOOPBACK_HOST = ["localhost", "127.0.0.1", "::1"].includes(window.location.hostname);
const HOSTED_CHUNK_SIZE_BYTES = 3 * 1024 * 1024;

function uploadZipViaXhr(file: File, onProgress?: (pct: number) => void): Promise<Project> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    // Bounded: analysis runs inside this one request, so allow generous
    // time for large repos but fail instead of hanging forever.
    xhr.timeout = 600_000;
    xhr.open("POST", apiRequestUrl("/api/projects/upload"));
    if (API_TOKEN) xhr.setRequestHeader("Authorization", `Bearer ${API_TOKEN}`);
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && onProgress) {
        onProgress(Math.round((ev.loaded / ev.total) * 100));
      }
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(xhr.responseText) as Project);
        } catch {
          reject(
            new ApiError("Backend returned an invalid JSON response.", "response", xhr.status)
          );
        }
      } else {
        reject(getHttpError(xhr.status, xhr.responseText, `Upload failed (${xhr.status})`));
      }
    };
    xhr.onerror = () => reject(new ApiError("Network error while uploading ZIP file.", "network"));
    xhr.ontimeout = () => reject(new ApiError("ZIP upload timed out.", "timeout"));
    xhr.onabort = () => reject(new ApiError("ZIP upload was aborted.", "aborted"));
    const formData = new FormData();
    formData.append("file", file);
    xhr.send(formData);
  });
}

async function uploadZipChunked(
  file: File,
  onProgress?: (pct: number) => void
): Promise<Project> {
  // Hosted functions cap request bodies at ~4.5 MB, so send the archive as
  // small parts through the API; the server assembles and analyses it.
  const uploadId =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID().replace(/-/g, "")
      : `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
  const total = Math.max(1, Math.ceil(file.size / HOSTED_CHUNK_SIZE_BYTES));
  for (let index = 0; index < total; index += 1) {
    const start = index * HOSTED_CHUNK_SIZE_BYTES;
    const formData = new FormData();
    formData.append("upload_id", uploadId);
    formData.append("index", String(index));
    formData.append("total", String(total));
    formData.append("chunk", file.slice(start, start + HOSTED_CHUNK_SIZE_BYTES), "part.bin");
    let res: Response;
    try {
      res = await fetch(apiRequestUrl("/api/projects/upload/chunk"), withAuthHeaders({
        method: "POST",
        body: formData,
      }));
    } catch {
      throw new ApiError("Network error while uploading ZIP file.", "network");
    }
    if (!res.ok) {
      throw getHttpError(res.status, await res.text(), `Upload failed (${res.status})`);
    }
    onProgress?.(Math.round(((index + 1) / total) * 100));
  }
  return requestJson<Project>("/api/projects/upload/complete", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ upload_id: uploadId, filename: file.name, total }),
  });
}

export const api = {
  health: (init?: RequestInit) => requestJson<{ status: string }>("/api/health", init),
  listProjects: () => requestJson<Project[]>("/api/projects"),

  deleteProject: (projectId: string) =>
    requestJson<{ deleted: string }>(`/api/projects/${encodeURIComponent(projectId)}`, {
      method: "DELETE",
    }),
  getProject: (id: string) => requestJson<Project>(`/api/projects/${id}`),
  createDemoProject: () =>
    requestJson<Project>("/api/projects/demo", {
      method: "POST",
    }),
  uploadZip: (file: File, onProgress?: (pct: number) => void): Promise<Project> =>
    IS_LOOPBACK_HOST ? uploadZipViaXhr(file, onProgress) : uploadZipChunked(file, onProgress),
  importGithub: (url: string, branch?: string) =>
    requestJson<Project>("/api/projects/github", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url, branch: branch || null }),
    }),
  getAnalysis: (id: string) => requestJson<AnalysisSummary>(`/api/projects/${id}/analysis`),
  getAnalysisBundle: (id: string) =>
    requestJson<AnalysisBundle>(`/api/projects/${id}/analysis-bundle`),
  getIntelligence: (id: string) =>
    requestJson<ProjectIntelligenceResponse>(`/api/projects/${id}/intelligence`),
  searchSymbols: (id: string, query: string) =>
    requestJson<SearchResult[]>(
      `/api/projects/${id}/search?${new URLSearchParams({ q: query }).toString()}`
    ),
  getTraversal: (
    id: string,
    nodeId: string,
    options: TraversalOptions = {}
  ): Promise<TraversalResponse> => {
    const query = new URLSearchParams({ node_id: nodeId });
    if (options.direction !== undefined) query.set("direction", options.direction);
    if (options.relationship !== undefined) {
      query.set("relationship", options.relationship);
    }
    if (options.depth !== undefined) query.set("depth", String(options.depth));
    return requestJson<TraversalResponse>(
      `/api/projects/${id}/traversal?${query.toString()}`
    );
  },
  getWorkflow: (id: string, nodeId: string, depth?: number) => {
    const query = new URLSearchParams({ node_id: nodeId });
    if (depth !== undefined) query.set("depth", String(depth));
    return requestJson<WorkflowSummary>(
      `/api/projects/${id}/workflow?${query.toString()}`
    );
  },
  getGraph: (id: string) => requestJson<GraphData>(`/api/projects/${id}/graph`),
  getDependencies: (id: string) => requestJson<GraphData>(`/api/projects/${id}/dependencies`),
  getCallGraph: (id: string) => requestJson<GraphData>(`/api/projects/${id}/call-graph`),
  getExecutionFlow: (id: string) => requestJson<ExecutionFlowResponse>(`/api/projects/${id}/execution-flow`),
  getFiles: (id: string) =>
    requestJson<{ tree: FileTreeNode[]; file_count: number }>(`/api/projects/${id}/files`),
  getFileContent: (id: string, path: string) =>
    requestJson<FileContentResponse>(
      `/api/projects/${id}/files/content?file_path=${encodeURIComponent(path)}`
    ),
  getImpact: (id: string, nodeId: string) =>
    requestJson<ImpactReport>(
      `/api/projects/${id}/impact?node_id=${encodeURIComponent(nodeId)}`
    ),
  synthlm: {
    state: (id: string) =>
      requestJson<SynthLmIndexState>(`/api/projects/${id}/synthlm/state`),
    index: (id: string, rebuild = false) =>
      requestJson<SynthLmIndexState>(`/api/projects/${id}/synthlm/index`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rebuild }),
      }),
    chat: (
      id: string,
      payload: SynthLmChatRequest,
      onEvent: (event: SynthLmStreamEvent) => void,
      signal?: AbortSignal
    ) => streamNdjson(`/api/projects/${id}/synthlm/chat`, payload, onEvent, signal),
    connected: (
      id: string,
      payload: SynthLmChatRequest,
      onEvent: (event: SynthLmStreamEvent) => void,
      signal?: AbortSignal
    ) => streamNdjson(`/api/projects/${id}/synthlm/drive`, payload, onEvent, signal),
    snippet: (id: string, path: string, start = 1, end?: number) => {
      const query = new URLSearchParams({ file_path: path, start: String(start) });
      if (end !== undefined) query.set("end", String(end));
      return requestJson<{
        path: string;
        start: number;
        end: number;
        text: string;
        total_lines: number;
      }>(`/api/projects/${id}/synthlm/snippet?${query.toString()}`);
    },
    handoff: (
      id: string,
      payload: {
        question?: string;
        answer?: string;
        citations?: unknown[];
        stats?: Record<string, unknown>;
      }
    ) =>
      requestJson<SynthLmHandoff>(`/api/projects/${id}/synthlm/handoff`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    check: (id: string, answer: string) =>
      requestJson<SynthLmCheck>(`/api/projects/${id}/synthlm/check`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answer }),
      }),
    tree: (id: string) =>
      requestJson<SynthLmTree>(`/api/projects/${id}/synthlm/tree`),
    annotate: (id: string) =>
      requestJson<{ notes: Record<string, string>; cached: boolean }>(
        `/api/projects/${id}/synthlm/tree/annotate`,
        { method: "POST" }
      ),
    last: (id: string) =>
      requestJson<{
        question: string | null;
        answer: string | null;
        citations: SynthLmStreamEvent["citations"] | null;
        grounded: boolean | null;
        prompt_tokens: number | null;
        evidence: string[] | null;
      }>(`/api/projects/${id}/synthlm/last`),
    report: (id: string) =>
      requestJson<SynthLmReport>(`/api/projects/${id}/synthlm/report`),
    selftest: (id: string) =>
      requestJson<SynthLmSelftest>(`/api/projects/${id}/synthlm/selftest`, {
        method: "POST",
      }),
    llmModels: (id: string) =>
      requestJson<SynthLmLlmModels>(`/api/projects/${id}/synthlm/llm/models`),
    llmConfig: (
      id: string,
      payload: { kind: SynthLmLlmKind; base_url: string; model: string; api_key: string }
    ) =>
      requestJson<SynthLmLlmConfigResult>(
        `/api/projects/${id}/synthlm/llm/config`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      ),
    llmDiscover: (
      id: string,
      payload: { kind: SynthLmLlmKind; base_url: string; api_key: string }
    ) =>
      requestJson<SynthLmDiscoverResult>(
        `/api/projects/${id}/synthlm/llm/discover`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      ),
    llmDisconnect: (id: string) =>
      requestJson<{ ok: boolean }>(`/api/projects/${id}/synthlm/llm/disconnect`, {
        method: "POST",
      }),
  },
};
