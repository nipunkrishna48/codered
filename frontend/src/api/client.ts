import type {
  AnalysisBundle,
  AnalysisSummary,
  ChatResponse,
  ExecutionFlowResponse,
  FileContentResponse,
  FileTreeNode,
  GraphData,
  ImpactReport,
  Project,
  ProjectIntelligenceResponse,
  SearchResult,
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

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(apiRequestUrl(url), init);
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

export const api = {
  health: (init?: RequestInit) => requestJson<{ status: string }>("/api/health", init),
  listProjects: () => requestJson<Project[]>("/api/projects"),
  getProject: (id: string) => requestJson<Project>(`/api/projects/${id}`),
  createDemoProject: () =>
    requestJson<Project>("/api/projects/demo", {
      method: "POST",
    }),
  uploadZip: (file: File, onProgress?: (pct: number) => void): Promise<Project> => {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", apiRequestUrl("/api/projects/upload"));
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
              new ApiError(
                "Backend returned an invalid JSON response.",
                "response",
                xhr.status
              )
            );
          }
        } else {
          reject(
            getHttpError(
              xhr.status,
              xhr.responseText,
              `Upload failed (${xhr.status})`
            )
          );
        }
      };
      xhr.onerror = () =>
        reject(new ApiError("Network error while uploading ZIP file.", "network"));
      xhr.ontimeout = () =>
        reject(new ApiError("ZIP upload timed out.", "timeout"));
      xhr.onabort = () =>
        reject(new ApiError("ZIP upload was aborted.", "aborted"));
      const formData = new FormData();
      formData.append("file", file);
      xhr.send(formData);
    });
  },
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
      `/api/projects/${id}/files/content?path=${encodeURIComponent(path)}`
    ),
  getImpact: (id: string, nodeId: string) =>
    requestJson<ImpactReport>(
      `/api/projects/${id}/impact?node_id=${encodeURIComponent(nodeId)}`
    ),
  chat: (
    id: string,
    question: string,
    history: Array<{ role: "user" | "assistant"; content: string }>,
    focusNodeId?: string
  ) =>
    requestJson<ChatResponse>(`/api/projects/${id}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, history, focus_node_id: focusNodeId || null }),
    }),
};
