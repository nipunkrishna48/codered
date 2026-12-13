import React, { useEffect, useRef } from "react";

/**
 * Interactive particle owl background. The particle module is lazy-loaded so
 * the landing paint isn't blocked by its point data; it draws behind content
 * and particles repel from the pointer anywhere on the page (the module
 * listens on the window — see src/lib/particle-owl.ts).
 */
export const ParticleOwlCanvas: React.FC<{ className?: string }> = ({ className }) => {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    let cleanup: (() => void) | undefined;
    let cancelled = false;
    import("../lib/particle-owl")
      .then((mod) => {
        if (!cancelled && ref.current) {
          cleanup = mod.mountParticleOwl(ref.current, { count: 14000, radius: 120, particleSize: 1.15 });
        }
      })
      .catch(() => {
        // Decorative only — a failed load leaves the plain background.
      });
    return () => {
      cancelled = true;
      cleanup?.();
    };
  }, []);

  return <canvas ref={ref} className={className} aria-hidden="true" />;
};
