import React, { useEffect, useRef } from "react";

export type ParticleShape = "ring" | "wave" | "cluster" | "helix";

interface ParticleShapeCanvasProps {
  shape: ParticleShape;
  className?: string;
}

/**
 * Baked-in ambient particle object for section backgrounds: points sampled
 * along a parametric shape (ring / wave / cluster / helix), drifting and
 * twinkling in gold/violet. Pauses off-screen; static frame under
 * prefers-reduced-motion. Pure decoration — pointer-events none.
 */
export const ParticleShapeCanvas: React.FC<ParticleShapeCanvasProps> = ({ shape, className }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    let raf = 0;
    let running = true;
    let visible = true;
    let w = 0;
    let h = 0;

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 1.75);
      w = rect.width;
      h = rect.height;
      canvas.width = Math.max(1, Math.round(w * dpr));
      canvas.height = Math.max(1, Math.round(h * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const rand = (seed: number) => {
      const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
      return x - Math.floor(x);
    };

    const draw = (t: number) => {
      if (!w || !h) return;
      ctx.clearRect(0, 0, w, h);
      const gold = (a: number) => `rgba(233,180,94,${a})`;
      const violet = (a: number) => `rgba(161,119,255,${a})`;
      const dot = (x: number, y: number, r: number, fill: string) => {
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fillStyle = fill;
        ctx.fill();
      };

      if (shape === "ring") {
        const cx = w / 2;
        const cy = h / 2;
        const baseR = Math.min(w, h) * 0.36;
        for (let i = 0; i < 220; i++) {
          const frac = i / 220;
          const ang = frac * Math.PI * 2 + t * 0.00012;
          const jitter = (rand(i) - 0.5) * 10;
          const r = baseR + jitter + Math.sin(t * 0.001 + i * 0.35) * 2.5;
          const tw = 0.35 + 0.65 * Math.abs(Math.sin(t * 0.0016 + i * 1.7));
          dot(cx + Math.cos(ang) * r, cy + Math.sin(ang) * r * 0.62, 1.1 + rand(i + 99) * 1.3, i % 3 ? gold(0.75 * tw) : violet(0.7 * tw));
        }
        // sparse inner echo ring, counter-rotating
        for (let i = 0; i < 90; i++) {
          const ang = (i / 90) * Math.PI * 2 - t * 0.0002;
          const r = baseR * 0.62 + Math.sin(t * 0.0012 + i) * 3;
          dot(cx + Math.cos(ang) * r, cy + Math.sin(ang) * r * 0.62, 0.9, violet(0.5));
        }
      } else if (shape === "wave") {
        const rows = 4;
        for (let row = 0; row < rows; row++) {
          const baseY = (h / (rows + 1)) * (row + 1);
          for (let x = 0; x < w; x += 14) {
            const phase = x * 0.018 + t * 0.0016 + row * 1.3;
            const y = baseY + Math.sin(phase) * (10 + row * 4) * Math.sin(x * 0.004 + row);
            const tw = 0.3 + 0.7 * Math.abs(Math.sin(phase * 1.7));
            dot(x, y, 1 + (row % 2) * 0.5, row % 2 ? gold(0.55 * tw) : violet(0.5 * tw));
          }
        }
      } else if (shape === "helix") {
        const cx = w / 2;
        const strands = 2;
        for (let s = 0; s < strands; s++) {
          for (let i = 0; i < 90; i++) {
            const frac = i / 90;
            const y = frac * h;
            const ang = frac * Math.PI * 5 + t * 0.0011 + s * Math.PI;
            const x = cx + Math.cos(ang) * w * 0.16;
            const depth = (Math.sin(ang) + 1) / 2;
            dot(x, y, 0.8 + depth * 1.8, s ? gold(0.35 + depth * 0.5) : violet(0.35 + depth * 0.5));
          }
        }
      } else {
        // cluster: elliptical starfield drifting slowly, twinkling
        for (let i = 0; i < 170; i++) {
          const ang = rand(i + 7) * Math.PI * 2;
          const rad = Math.sqrt(rand(i + 31));
          const x = w / 2 + Math.cos(ang) * rad * w * 0.46 + Math.sin(t * 0.0002 + i) * 3;
          const y = h / 2 + Math.sin(ang) * rad * h * 0.42 + Math.cos(t * 0.00017 + i * 1.3) * 3;
          const tw = 0.25 + 0.75 * Math.abs(Math.sin(t * 0.0013 + rand(i + 57) * 9));
          dot(x, y, 0.7 + rand(i + 91) * 1.6, i % 4 ? gold(0.6 * tw) : violet(0.55 * tw));
        }
      }
    };

    const loop = (t: number) => {
      if (running && visible) draw(t);
      raf = requestAnimationFrame(loop);
    };

    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    const io = new IntersectionObserver(
      (entries) => {
        visible = entries[0]?.isIntersecting ?? true;
      },
      { threshold: 0.02 }
    );
    io.observe(canvas);

    if (reduced) {
      draw(1200);
    } else {
      raf = requestAnimationFrame(loop);
    }

    return () => {
      running = false;
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
    };
  }, [shape]);

  return <canvas ref={canvasRef} aria-hidden="true" className={className} />;
};
