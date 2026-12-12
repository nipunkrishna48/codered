# Laptop Scroll Scene — plan

Date: 2026-12-13. Reference: https://github.com/Thakuma07/Shopify-TheRenaissance-ScrollAnimation (cloned, inspected).
Assets: `C:\Users\deep\Downloads\sucksum\` (9 WhatsApp JPEGs, timestamps 23:21:33–36).

## Reference technique (what the repo actually does)

- Vite + Three.js + Lenis + GSAP deps; two stacked full-screen WebGL canvases.
- Each layer is a plane with a custom fragment shader: aspect-cover UVs, Sobel
  edge detection, FBM value-noise.
- Top layer (`coverFragment`): radial dissolve mask — as scroll progress rises,
  the image dissolves outward from center (noise-jittered edge), revealing the
  layer beneath; grayscale ramps in over the first 40%.
- Bottom layer (`coverFragmentReverse`): starts dark/grayscale with glowing
  Sobel edges ("sketch"), transitions to full color as progress completes.
- Lenis smooth-scroll drives `progress` (0→1 over page scroll); a single RAF
  renders both layers every frame.

## Our assets — story order (verified visually)

| # | File (timestamp) | Scene |
|---|---|---|
| 1 | 11.21.33 PM | Laptop far left, small; "LEARN WHEN YOU VIBE" right |
| 2 | 11.21.34 PM | Laptop medium, screen readable |
| 3 | 11.21.34 PM (1) | Laptop close, screen fills frame |
| 4 | 11.21.34 PM (2) | Extreme close-up, screen tilted/filling frame |
| 5 | 11.21.34 PM (3) | Screen flat full-bleed, gold waves begin |
| 6 | 11.21.35 PM | Light burst building at bottom |
| 7 | 11.21.35 PM (1) | White-gold flash (transition peak) |
| 8 | 11.21.35 PM (2) | Landing scene revealed amid burst |
| 9 | 11.21.36 PM | Settled landing scene (headline left, owl right) |

## Adaptation mapping (reference → this repo)

The reference crossfades exactly 2 textures via shader dissolve. We have a
9-still chain, so the port keeps its scroll-driven layered-reveal structure but
renders on a single 2D canvas (no Three.js/Lenis dependency added):

- Sticky pinned stage (340vh scroll track, canvas 100svh) inserted between the
  landing header and the hero — the "window" the scene plays in.
- Progress segments:
  - 0.00–0.34 — stills 1→2→3: push-in toward the laptop (crossfade + scale 1.00→1.08)
  - 0.34–0.58 — stills 3→4→5: enter the screen (scale→1.10)
  - 0.58–0.80 — stills 5→6→7: light burst builds to the flash frame
  - 0.80–1.00 — flash recedes → 8→9 settled landing still; canvas fades out in
    the last 7% so the real DOM hero (same headline/owl composition) takes over
    seamlessly — the transition into the actual landing page.
- The reference's center-out dissolve is echoed by the flash midpoint: the
  screen "opens" through light rather than a hard cut.

## Smoothness system

- Scroll reads raw position each RAF; render progress lerps toward it
  (factor 0.085) — heavy smoothing like Lenis without the dependency.
- Crossfades use smoothstep weights; scale interpolates continuously so
  consecutive stills read as one camera move, not cuts.
- Canvas capped at DPR 1.75; cover-fit math identical to the reference shader's
  aspect-ratio UV correction.
- Images preload progressively (first frames first); canvas stays hidden until
  frame 1 is ready, then fades in. Missing later frames fall back to the
  previous still.
- `prefers-reduced-motion`: scene renders as a single static final still
  (no scroll trap, no animation).

## Assets

Ordered stills copied to `frontend/public/scene/scene-01.jpg … scene-09.jpg`,
resized to 1600px wide, JPEG q82 (WhatsApp originals are 1600px already;
re-encode at consistent size/quality). Estimated total ≈2–3 MB lazy-loaded.

## Fallbacks / risks

- Slow network: canvas fades in only when frame 1 loads; hero still reachable
  by scrolling (scene is additive, never blocks content).
- Mobile: same canvas, cover-cropped; scroll track shorter via CSS (260vh).
- If a still fails to load, its segment holds the previous frame (no blanks).
- GPU: single 2D canvas, no WebGL context — safe on low-end devices.

## Verification

Build + Playwright screenshots at progress ≈0 / 0.3 / 0.65 / 0.85 / end-of-scene
(lerp settled), checking: story order, no hard cuts, flash peak, and the final
fade into the unchanged DOM hero. Existing landing content below the scene
(engines, capabilities, method) unchanged.

## Revision (2026-12-13): source is now video, not stills

The nine WhatsApp stills were replaced by the user's 4K video
(`sucksum/4k vid.mp4`, 3840×2160, 24fps, 10s). Frames extracted at 12fps
(120 frames, 1280px wide) into `frontend/public/scene/frame-001..120.jpg`.
Video beats: desk push-in 0–40% → into the screen ~61% → full landing scene
81–100% (matches the settled DOM hero composition).

Final mapping implemented in `LaptopScrollScene.tsx`:

- p 0–0.78: 2D canvas crossfade-scrubs frames 0→93 (the video's own camera
  move provides the zoom; no extra scaling).
- p 0.78–0.97: **the reference shader effect** — Three.js layers ported from
  the repo (`coverFragment` radial noise dissolve on top of
  `coverFragmentReverse` sketch-to-color), with two modifications: ripple
  centre forced to dead centre (0.5, 0.5), gold-tinted Sobel edges in both
  shaders, and an eased smaller/slower radius curve (`pow(dp, 1.6)`).
  Top texture = frame 94, bottom = frame 120.
- p 0.97–1: canvas fades into the real DOM hero; spacer collapses with
  scroll compensation to the page top and Lenis is destroyed (one-way door;
  refresh replays). Lenis itself follows the reference pattern exactly:
  default instance, `lenis.raf(time)` inside the RAF loop, destroyed on
  completion/unmount — native scroll everywhere else.
- Refresh safety: forced scroll-to-top on mount + completion requires real
  user scroll past the scene end (no auto-fling from scroll restoration).
- Reduced motion: static final frame, no scroll trap.
