import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowDown } from "lucide-react";

const BASE = `${import.meta.env.BASE_URL}scene/`;
const FRAME_COUNT = 120; // extracted at 12fps from the 10s 4K source video
const DISSOLVE_AT = 0.7; // progress where the shader transition takes over
const DISSOLVE_FRAME = Math.round(DISSOLVE_AT * (FRAME_COUNT - 1)); // ~83

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const smooth = (t: number) => {
  const c = clamp01(t);
  return c * c * (3 - 2 * c);
};

type ThreeModule = typeof import("three");

interface GlState {
  renderer: InstanceType<ThreeModule["WebGLRenderer"]>;
  sceneTop: InstanceType<ThreeModule["Scene"]>;
  sceneBottom: InstanceType<ThreeModule["Scene"]>;
  camTop: InstanceType<ThreeModule["OrthographicCamera"]>;
  camBottom: InstanceType<ThreeModule["OrthographicCamera"]>;
  topMat: InstanceType<ThreeModule["ShaderMaterial"]>;
  bottomMat: InstanceType<ThreeModule["ShaderMaterial"]>;
}

/**
 * One-way scroll intro built from the source video's frames.
 * Stage 1 (2D canvas): crossfade-scrubbed frames — the camera push-in toward
 * the laptop and into its screen. Stage 2 (WebGL, the reference repo's
 * effect): the pre-transition frame dissolves radially from dead centre with
 * gold ripple edges, revealing the final frame sketch-to-color — landing the
 * viewer inside the settled scene, which then fades into the real hero.
 * At completion the spacer collapses (scroll compensated to top) and Lenis is
 * destroyed: the landing page scrolls natively and the scene cannot be
 * re-entered until refresh. Plan: docs/LAPTOP_SCROLL_PLAN.md
 */
export const LaptopScrollScene: React.FC = () => {
  const wrapRef = useRef<HTMLElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const glCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const hintRef = useRef<HTMLDivElement | null>(null);
  const [done, setDone] = useState(false);

  // Always start the scene at the top on (re)load.
  useLayoutEffect(() => {
    if ("scrollRestoration" in history) history.scrollRestoration = "manual";
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    const wrap = wrapRef.current;
    const canvas = canvasRef.current;
    const glCanvas = glCanvasRef.current;
    if (!wrap || !canvas || !glCanvas) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const images: HTMLImageElement[] = [];
    const loaded: boolean[] = new Array(FRAME_COUNT).fill(false);
    let cancelled = false;

    const frameUrl = (i: number) => `${BASE}frame-${String(i + 1).padStart(3, "0")}.jpg`;
    const loadOne = (i: number) =>
      new Promise<void>((resolve) => {
        const img = new Image();
        img.onload = () => {
          loaded[i] = true;
          resolve();
        };
        img.onerror = () => resolve();
        img.src = frameUrl(i);
        images[i] = img;
      });

    // First frames gate the reveal; the rest stream in behind the scroll.
    const firstReady = Promise.all([0, 1, 2, 3, 4, 5].map(loadOne));
    for (let i = 6; i < FRAME_COUNT; i += 1) void loadOne(i);

    let vw = window.innerWidth;
    let vh = window.innerHeight;

    // ---- Stage 2: reference shader dissolve (Three.js + Lenis, lazy) ----
    let gl: GlState | null = null;
    let lenis: { raf: (t: number) => void; destroy: () => void } | null = null;
    let glResizeHandler: (() => void) | null = null;

    const initGl = async () => {
      try {
        const THREE = await import("three");
        const Lenis = (await import("lenis")).default;
        const [vertexSrc, topSrc, bottomSrc] = await Promise.all([
          import("../lib/shaders/coverVertex.glsl?raw").then((m) => m.default as string),
          import("../lib/shaders/coverFragment.glsl?raw").then((m) => m.default as string),
          import("../lib/shaders/coverFragmentReverse.glsl?raw").then((m) => m.default as string),
        ]);
        if (cancelled) return;

        const renderer = new THREE.WebGLRenderer({
          canvas: glCanvas,
          antialias: true,
          alpha: true,
          powerPreference: "high-performance",
        });
        renderer.setClearColor(0x000000, 0);
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.75));

        const mkCam = () => {
          const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 10);
          cam.position.z = 1;
          return cam;
        };
        const sceneTop = new THREE.Scene();
        const sceneBottom = new THREE.Scene();
        const geometry = new THREE.PlaneGeometry(2, 2);
        const loader = new THREE.TextureLoader();
        const [topTex, bottomTex] = await Promise.all([
          loader.loadAsync(frameUrl(DISSOLVE_FRAME)),
          loader.loadAsync(frameUrl(FRAME_COUNT - 1)),
        ]);
        if (cancelled) return;
        topTex.colorSpace = THREE.SRGBColorSpace;
        bottomTex.colorSpace = THREE.SRGBColorSpace;

        renderer.setSize(vw, vh, false);

        const topMat = new THREE.ShaderMaterial({
          vertexShader: vertexSrc,
          fragmentShader: topSrc,
          transparent: true,
          uniforms: {
            uTexture: { value: topTex },
            uResolution: { value: new THREE.Vector2(vw, vh) },
            uImageResolution: { value: new THREE.Vector2(topTex.image.width, topTex.image.height) },
            uDissolve: { value: 0 },
            uCenter: { value: new THREE.Vector2(0.5, 0.5) },
            uTime: { value: 0 },
            uGrayscale: { value: 0 },
            uEdgeIntensity: { value: 0 },
            uEdgeBrightness: { value: 1 },
            uZoom: { value: 1 },
          },
        });
        const bottomMat = new THREE.ShaderMaterial({
          vertexShader: vertexSrc,
          fragmentShader: bottomSrc,
          transparent: true,
          uniforms: {
            uTexture: { value: bottomTex },
            uResolution: { value: new THREE.Vector2(vw, vh) },
            uImageResolution: { value: new THREE.Vector2(bottomTex.image.width, bottomTex.image.height) },
            uEdgeIntensity: { value: 0.6 },
            uDarkness: { value: 1 },
            uGrayscale: { value: 1 },
            uZoom: { value: 1.06 },
          },
        });
        sceneBottom.add(new THREE.Mesh(geometry, bottomMat));
        sceneTop.add(new THREE.Mesh(geometry, topMat));

        gl = {
          renderer,
          sceneTop,
          sceneBottom,
          camTop: mkCam(),
          camBottom: mkCam(),
          topMat,
          bottomMat,
        };

        const onResize = () => {
          if (!gl) return;
          gl.renderer.setSize(vw, vh, false);
          gl.topMat.uniforms.uResolution.value.set(vw, vh);
          gl.bottomMat.uniforms.uResolution.value.set(vw, vh);
        };
        glResizeHandler = onResize;
        window.addEventListener("resize", onResize);
        onResize();

        // Reference pattern: one Lenis instance, driven from the RAF loop.
        lenis = new Lenis() as unknown as typeof lenis;
      } catch {
        gl = null; // fall back to the 2D frame scrub only
      }
    };

    void initGl();

    const renderTransition = (dpRaw: number, now: number) => {
      if (!gl) return;
      // Small, slow gold ripple from dead centre: eased radius growth, B&W
      // sketch phase held readable, colour lands as the ripple completes.
      // dpRaw here is the ripple's own lagged progress (see tick), not scroll.
      const dp = Math.pow(dpRaw, 1.6);
      const top = gl.topMat.uniforms;
      top.uDissolve.value = dp * 0.92;
      top.uGrayscale.value = Math.min(1, dpRaw / 0.25);
      top.uEdgeIntensity.value = dp * 1.15;
      top.uEdgeBrightness.value = 1.15 - dp * 0.5;
      top.uZoom.value = 1 + dp * 0.05;
      top.uTime.value = now * 0.001;
      const bottom = gl.bottomMat.uniforms;
      const p2 = clamp01((dpRaw - 0.15) / 0.55);
      bottom.uEdgeIntensity.value = 0.95 * (1 - p2);
      bottom.uDarkness.value = (1 - p2) * 0.85;
      bottom.uGrayscale.value = 1 - p2;
      bottom.uZoom.value = 1.06 - dp * 0.06;
      gl.renderer.autoClear = true;
      gl.renderer.render(gl.sceneBottom, gl.camBottom);
      gl.renderer.autoClear = false;
      gl.renderer.render(gl.sceneTop, gl.camTop);
      gl.renderer.autoClear = true;
    };

    const drawCover = (img: HTMLImageElement, alpha: number) => {
      if (!img.naturalWidth) return;
      const cover = Math.max(vw / img.naturalWidth, vh / img.naturalHeight);
      const dw = img.naturalWidth * cover;
      const dh = img.naturalHeight * cover;
      ctx.globalAlpha = alpha;
      ctx.drawImage(img, (vw - dw) / 2, (vh - dh) / 2, dw, dh);
      ctx.globalAlpha = 1;
    };

    const draw = (p: number) => {
      ctx.clearRect(0, 0, vw, vh);
      const fFloat = (clamp01(p / DISSOLVE_AT) * DISSOLVE_FRAME);
      const i0 = Math.min(FRAME_COUNT - 2, Math.floor(fFloat));
      const frac = fFloat - i0;
      if (loaded[i0]) drawCover(images[i0], 1);
      const fade = smooth((frac - 0.25) / 0.5);
      if (loaded[i0 + 1] && fade > 0) drawCover(images[i0 + 1], fade);
    };

    const resize = () => {
      vw = window.innerWidth;
      vh = window.innerHeight;
      const dpr = Math.min(window.devicePixelRatio || 1, 1.75);
      canvas.width = Math.round(vw * dpr);
      canvas.height = Math.round(vh * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      draw(current);
    };

    let current = 0;
    let ripple = 0;
    let raf = 0;
    let ready = false;
    let completed = false;
    let sawScroll = false;

    const targetProgress = () => {
      const rect = wrap.getBoundingClientRect();
      const total = rect.height - vh;
      if (total <= 0) return 0;
      return clamp01(-rect.top / total);
    };

    const complete = () => {
      if (completed) return;
      completed = true;
      // One-way door: kill the smooth-scroll hijack and stop the loop so the
      // landing page scrolls natively from here on. Collapse happens before
      // the jump so document height is already final — land at the very top
      // (header + hero), never mid-page.
      lenis?.destroy();
      lenis = null;
      cancelled = true;
      wrap.style.height = "0px";
      window.scrollTo(0, 0);
      setDone(true);
    };

    const tick = (now: number) => {
      if (cancelled) return;
      lenis?.raf(now);
      const target = targetProgress();
      if (target > 0.02) sawScroll = true;
      // Complete on the *actual* scroll position, not the lagging lerp.
      if (sawScroll && target >= 0.995) {
        complete();
        return;
      }
      const next = current + (target - current) * 0.16;
      if (Math.abs(next - current) > 0.00005 || !ready) {
        current = next;
        if (ready) {
          draw(current);
          const baseFade = 1 - smooth((current - 0.96) / 0.04) * 0.92;
          const glIn = gl ? smooth((current - (DISSOLVE_AT - 0.03)) / 0.06) : 0;
          canvas.style.opacity = String(Math.max(0, baseFade * (1 - glIn)));
          glCanvas.style.opacity = String(Math.max(0, baseFade * glIn));
          if (gl && current > DISSOLVE_AT - 0.05) {
            // The ripple trails the scroll: it eases toward the dissolve
            // target slowly, so it ripples outward + changes slower than
            // every other scroll-driven element on the page.
            const dpTarget = clamp01((current - DISSOLVE_AT) / 0.27);
            ripple += (dpTarget - ripple) * 0.045;
            renderTransition(ripple, now);
          }
          if (hintRef.current) {
            hintRef.current.style.opacity = String(1 - smooth(current / 0.06));
          }
        }
      }
      raf = requestAnimationFrame(tick);
    };

    resize();
    window.addEventListener("resize", resize);

    firstReady.then(() => {
      if (cancelled) return;
      ready = true;
      canvas.style.opacity = "1";
      current = targetProgress();
      draw(current);
      raf = requestAnimationFrame(tick);
    });

    return () => {
      cancelled = true;
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      if (glResizeHandler) window.removeEventListener("resize", glResizeHandler);
      lenis?.destroy();
      if (gl) {
        gl.renderer.dispose();
        gl = null;
      }
    };
  }, []);

  if (done) {
    return <section aria-hidden="true" className="h-0" />;
  }

  if (typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    return (
      <section aria-label="Clavicule landing scene" className="relative">
        <img
          src={`${BASE}frame-${FRAME_COUNT}.jpg`}
          alt=""
          aria-hidden="true"
          draggable={false}
          className="h-[70vh] w-full object-cover"
        />
      </section>
    );
  }

  return (
    <section
      ref={wrapRef}
      aria-label="Intro: zoom from a laptop scene into the Clavicule landing page"
      className="relative h-[340vh] max-lg:h-[260vh]"
    >
      <div className="pointer-events-none fixed inset-0 z-30 overflow-hidden bg-clavicule-void">
        <canvas ref={canvasRef} className="absolute inset-0 h-full w-full opacity-0" aria-hidden="true" />
        <canvas ref={glCanvasRef} className="absolute inset-0 h-full w-full opacity-0 [filter:brightness(1.07)_saturate(1.18)]" aria-hidden="true" />
        <div
          ref={hintRef}
          className="cv-scroll-hint-in pointer-events-none absolute bottom-8 left-8 flex flex-col items-start gap-2 sm:left-12"
        >
          <span className="font-mono text-sm font-semibold uppercase tracking-[0.34em] text-clavicule-gold drop-shadow-[0_0_12px_rgba(233,180,94,0.55)]">
            Scroll to enter
          </span>
          <ArrowDown className="h-8 w-8 animate-bounce text-clavicule-gold drop-shadow-[0_0_14px_rgba(233,180,94,0.6)]" />
        </div>
      </div>
    </section>
  );
};
