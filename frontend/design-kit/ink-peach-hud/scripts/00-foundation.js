// ink-peach-hud/00-foundation: Foundation (page base)
// dk: knob reader + motion gate shared by every animated chunk, so JS motion follows the theme.
window.dk = window.dk || {
  knob(name, fallback = "") { const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim(); return v || fallback; },
  num(name, fallback) { const v = parseFloat(this.knob(name)); return Number.isFinite(v) ? v : fallback; },
  dur(seconds) { return seconds * this.num("--motion", 1); },
  ok() { return !matchMedia("(prefers-reduced-motion: reduce)").matches; },
  /** resolve any CSS colour (var(), color-mix) to rgb() so GSAP can tween it */
  color(value) { const el = document.createElement("i"); el.style.color = value; document.body.appendChild(el); const c = getComputedStyle(el).color; el.remove(); return c; },
};
