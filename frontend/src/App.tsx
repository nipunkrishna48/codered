import React, { useEffect, useState } from "react";
import { BackendConnectionProvider } from "./api/BackendConnectionProvider";
import { api } from "./api/client";
import { DashboardShell } from "./components/DashboardShell";
import { LandingPage } from "./components/LandingPage";
import { UploadPage } from "./components/UploadPage";
import type { Project } from "./types/api";

type Screen = "landing" | "upload" | "dashboard";

export function App() {
  const [screenHistory, setScreenHistory] = useState<Screen[]>(["landing"]);
  const [screenIndex, setScreenIndex] = useState(0);
  const screen = screenHistory[screenIndex];
  const [activeProject, setActiveProject] = useState<Project | null>(null);
  const [isLoadingDemo, setIsLoadingDemo] = useState(false);
  const [demoError, setDemoError] = useState<string | null>(null);

  const goToScreen = (next: Screen) => {
    if (screen === next) return;
    setScreenHistory((history) => [
      ...history.slice(0, screenIndex + 1),
      next,
    ]);
    setScreenIndex((index) => index + 1);
  };

  const goBackScreen = () => {
    setScreenIndex((index) => Math.max(0, index - 1));
  };

  const previousScreenLabel =
    screenIndex > 0
      ? screenHistory[screenIndex - 1] === "upload"
        ? "Import repository"
        : "Landing page"
      : undefined;

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [screen]);

  const handleTryDemo = async () => {
    if (isLoadingDemo) return;
    setIsLoadingDemo(true);
    setDemoError(null);
    try {
      const proj = await api.createDemoProject();
      setActiveProject(proj);
      goToScreen("dashboard");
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
          onExploreClick={() => goToScreen("upload")}
          onTryDemo={handleTryDemo}
          isLoadingDemo={isLoadingDemo}
        />
      )}

      {screen === "upload" && (
        <UploadPage
          onBack={goBackScreen}
          onProjectReady={(proj) => {
            setActiveProject(proj);
            goToScreen("dashboard");
          }}
          onTryDemo={handleTryDemo}
          isLoadingDemo={isLoadingDemo}
        />
      )}

      {screen === "dashboard" && activeProject && (
        <DashboardShell
          key={activeProject.id}
          project={activeProject}
          onGoHome={() => goToScreen("landing")}
          onGoUpload={() => goToScreen("upload")}
          onGoBack={goBackScreen}
          previousScreenLabel={previousScreenLabel}
          onRetryDemo={handleTryDemo}
        />
      )}
    </BackendConnectionProvider>
  );
}

export default App;
