const configuredApiBase = import.meta.env.VITE_API_BASE_URL?.trim();

if (configuredApiBase) {
  const parsedApiBase = new URL(configuredApiBase);
  if (parsedApiBase.protocol !== "http:" && parsedApiBase.protocol !== "https:") {
    throw new Error("VITE_API_BASE_URL must use http:// or https://.");
  }
}

export const API_BASE = configuredApiBase
  ? new URL(configuredApiBase).origin
  : "";

export function apiRequestUrl(path: string): string {
  return `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
}

export function projectWebSocketUrl(projectId: string): string {
  const url = new URL(
    `/ws/projects/${encodeURIComponent(projectId)}`,
    API_BASE || window.location.origin
  );

  if (url.protocol === "https:") {
    url.protocol = "wss:";
  } else if (url.protocol === "http:") {
    url.protocol = "ws:";
  } else {
    throw new Error("The backend URL must use HTTP or HTTPS.");
  }

  return url.toString();
}
