import React, { useEffect, useState } from "react";
import { BackendConnectionProvider } from "./api/BackendConnectionProvider";
import { api } from "./api/client";
import { DashboardShell } from "./components/DashboardShell";
import { LandingPage } from "./components/LandingPage";
import { UploadPage } from "./components/UploadPage";
import type { Project } from "./types/api";

type Screen = "landing" | "upload" | "dashboard";

export function App() {
  const [screen, setScreen] = useState<Screen>("landing");
  const [activeProject, setActiveProject] = useState<Project | null>(null);
  const [isLoadingDemo, setIsLoadingDemo] = useState(false);
  const [demoError, setDemoError] = useState<string | null>(null);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [screen]);

  const handleTryDemo = async () => {
    setIsLoadingDemo(true);
    setDemoError(null);
    try {
      const proj = await api.createDemoProject();
      setActiveProject(proj);
      setScreen("dashboard");
    } catch (err) {
      setDemoError(
        err instanceof Error ? err.message : "Unable to connect to analysis backend."
      );
    } finally {
      setIsLoadingDemo(false);
    }
  };

  return (
    <BackendConnectionProvider>
      {demoError && (
        <div role="alert" className="cv-error-state fixed bottom-4 right-4 z-50 flex max-w-md items-center justify-between gap-3 p-3.5 text-left text-xs shadow-cv-panel">
          <span>{demoError}</span>
          <button
            type="button"
            onClick={() => setDemoError(null)}
            className="cv-icon-button h-7 w-7 shrink-0 border-clavicule-red/50 text-clavicule-danger hover:border-clavicule-gold"
            aria-label="Dismiss error"
          >
            ×
          </button>
        </div>
      )}

      {screen === "landing" && (
        <LandingPage
          onExploreClick={() => setScreen("upload")}
          onTryDemo={handleTryDemo}
          isLoadingDemo={isLoadingDemo}
        />
      )}

      {screen === "upload" && (
        <UploadPage
          onBack={() => setScreen("landing")}
          onProjectReady={(proj) => {
            setActiveProject(proj);
            setScreen("dashboard");
          }}
          onTryDemo={handleTryDemo}
          isLoadingDemo={isLoadingDemo}
        />
      )}

      {screen === "dashboard" && activeProject && (
        <DashboardShell
          project={activeProject}
          onGoHome={() => setScreen("landing")}
          onGoUpload={() => setScreen("upload")}
        />
      )}
    </BackendConnectionProvider>
  );
}

export default App;
