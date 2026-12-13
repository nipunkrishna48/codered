import React, { createContext, useContext, useEffect, useState } from "react";
import { api, ApiError } from "./client";

export type BackendConnectionStatus =
  | "connected"
  | "connecting"
  | "disconnected"
  | "error";

const BackendConnectionContext = createContext<BackendConnectionStatus | null>(null);
const HEALTH_CHECK_TIMEOUT_MS = 5_000;
const HEALTH_CHECK_INTERVAL_MS = 30_000;

export const BackendConnectionProvider: React.FC<React.PropsWithChildren> = ({
  children,
}) => {
  const [status, setStatus] = useState<BackendConnectionStatus>("connecting");

  useEffect(() => {
    let active = true;
    let controller: AbortController | null = null;
    let timeoutId: number | undefined;

    const checkConnection = async () => {
      controller?.abort();
      const currentController = new AbortController();
      controller = currentController;
      setStatus("connecting");
      timeoutId = window.setTimeout(
        () => currentController.abort(),
        HEALTH_CHECK_TIMEOUT_MS
      );

      try {
        const health = await api.health({ signal: currentController.signal });
        if (!health || typeof health !== "object" || health.status !== "ok") {
          if (active) setStatus("error");
          return;
        }
        if (active) setStatus("connected");
      } catch (error) {
        if (!active) return;
        setStatus(
          error instanceof ApiError &&
            (error.kind === "http" || error.kind === "response")
            ? "error"
            : "disconnected"
        );
      } finally {
        if (timeoutId !== undefined) window.clearTimeout(timeoutId);
      }
    };

    void checkConnection();
    const intervalId = window.setInterval(
      () => void checkConnection(),
      HEALTH_CHECK_INTERVAL_MS
    );

    return () => {
      active = false;
      window.clearInterval(intervalId);
      if (timeoutId !== undefined) window.clearTimeout(timeoutId);
      controller?.abort();
    };
  }, []);

  return (
    <BackendConnectionContext.Provider value={status}>
      {children}
    </BackendConnectionContext.Provider>
  );
};

export function useBackendConnection(): BackendConnectionStatus {
  const status = useContext(BackendConnectionContext);
  if (status === null) {
    throw new Error("useBackendConnection must be used within BackendConnectionProvider.");
  }
  return status;
}
