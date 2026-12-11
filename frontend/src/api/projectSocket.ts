import { projectWebSocketUrl } from "./config";

export type ProjectSocketStatus =
  | "connecting"
  | "connected"
  | "disconnected"
  | "error";

export interface ProjectProgressMessage {
  project_id: string;
  stage: string;
  progress: number;
  detail: string;
}

interface ProjectSocketHandlers {
  onStatus?: (status: ProjectSocketStatus) => void;
  onProgress?: (message: ProjectProgressMessage) => void;
  onError?: (error: Error) => void;
}

function parseProgressMessage(raw: string): ProjectProgressMessage | null {
  const message: unknown = JSON.parse(raw);
  if (!message || typeof message !== "object") {
    throw new Error("Backend sent an unexpected WebSocket message.");
  }

  const value = message as Record<string, unknown>;
  if (value.type === "heartbeat") return null;

  if (
    typeof value.project_id === "string" &&
    typeof value.stage === "string" &&
    typeof value.progress === "number" &&
    Number.isInteger(value.progress) &&
    typeof value.detail === "string"
  ) {
    return {
      project_id: value.project_id,
      stage: value.stage,
      progress: value.progress,
      detail: value.detail,
    };
  }

  throw new Error("Backend sent an unexpected WebSocket message.");
}

export function connectProjectWebSocket(
  projectId: string,
  handlers: ProjectSocketHandlers = {}
): () => void {
  let closed = false;
  let retryAttempt = 0;
  let retryTimer: ReturnType<typeof setTimeout> | undefined;
  let socket: WebSocket | null = null;

  const retry = () => {
    if (closed) return;
    const delay = Math.min(1_000 * 2 ** retryAttempt, 30_000);
    retryAttempt += 1;
    retryTimer = setTimeout(connect, delay);
  };

  const connect = () => {
    if (closed) return;
    handlers.onStatus?.("connecting");

    try {
      socket = new WebSocket(projectWebSocketUrl(projectId));
    } catch (error) {
      handlers.onStatus?.("error");
      handlers.onError?.(
        error instanceof Error ? error : new Error("Unable to create WebSocket connection.")
      );
      retry();
      return;
    }

    const currentSocket = socket;
    currentSocket.onopen = () => {
      if (closed || socket !== currentSocket) return;
      retryAttempt = 0;
      handlers.onStatus?.("connected");
    };
    currentSocket.onmessage = (event: MessageEvent<string>) => {
      if (closed || socket !== currentSocket) return;
      try {
        const message = parseProgressMessage(event.data);
        if (message) handlers.onProgress?.(message);
      } catch (error) {
        handlers.onStatus?.("error");
        handlers.onError?.(
          error instanceof Error ? error : new Error("Unable to read WebSocket message.")
        );
      }
    };
    currentSocket.onerror = () => {
      if (closed || socket !== currentSocket) return;
      handlers.onStatus?.("error");
      handlers.onError?.(new Error("WebSocket connection error."));
    };
    currentSocket.onclose = () => {
      if (closed || socket !== currentSocket) return;
      socket = null;
      handlers.onStatus?.("disconnected");
      retry();
    };
  };

  connect();

  return () => {
    closed = true;
    if (retryTimer !== undefined) clearTimeout(retryTimer);
    socket?.close();
    socket = null;
    handlers.onStatus?.("disconnected");
  };
}
