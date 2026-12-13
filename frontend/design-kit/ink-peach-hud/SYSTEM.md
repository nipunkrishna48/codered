# Ink & Peach HUD

Source: RootreX (`github.com/deeptech760-stack/RootreX`, `ui/dist`), MIT. Reference screenshots: `assets/ui-overview.jpg`, `assets/ui-destinations.jpg`, `assets/hero.jpg`.

## Identity in one breath
A calm, dark, data-dense control surface. Everything sits on a muted ink-purple base and is shaped by
**soft dual shadows** (raised = `--nm-out`, pressed = `--nm-in`), not borders. There is exactly **one
accent, peach**, and three status colours (mint live, lavender routed/secure, rose danger). Labels are
tiny mono caps; numbers are always mono. Motion only reports change. A procedural WebGL eye can glow
behind the glass panels as the signature.

## Use it for / not for
- Use: dashboards, monitors, network/security/devops tools, control panels, admin consoles, live feeds.
- Not for: marketing pages, long reading, light themes, playful consumer apps.

## Tokens (exact, from `tokens.json`)
| Role | Token | Value |
|---|---|---|
| Base / low / high | `--bg` `--bg-lo` `--bg-hi` | #272036 #211b2e #2e2746 |
| Raised faces | `--surface` `--surface-2` | #2d2545 #322a4b |
| Inset well | `--well` | #241e35 |
| Text | `--fg` `--fg-dim` `--muted` | #DBD3EB #A79DC2 #6f6690 |
| Accent | `--peach` `--peach-deep` (text on peach `--on-peach`) | #F2B6A5 #E59D8A (#42221a) |
| Status | `--mint` `--lav` `--rose` | #9FE3C6 #C1AFEF #EF9FB2 |
| Glass panel | `--glass` | rgba(45,37,69,.70) + blur(7px) |
| Shadows | `--nm-out` `--nm-out-sm` `--nm-in` `--nm-in-sm` | raised / pressed pairs |
| Radius | `--radius` `--radius-sm` | 20px panels, 12px controls/wells |
| Fonts | `--font-display` `--font-mono` `--font-sans` | Chakra Petch / IBM Plex Mono / IBM Plex Sans |

Fonts: `<link href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">`

## Rules of the system
1. **Depth by shadow, not border.** Raised things (`.panel`, `.btn`, `.tab`, `.stop-btn`) use `--nm-out*`; things you read values from or type into (`.count`, chips, wells, inputs, active tab) are pressed in with `--nm-in*`. The only bordered element is an alert row (translucent rgba border).
2. **One peach thing per view** is the primary action or the most important number (`.btn-primary`, `.kpi.accent`). Peach also marks "you"/self rows.
3. **Status = colour + word.** live mint, routed/TLS lavender, cut/danger rose, off muted. Never colour alone.
4. **Type roles:** display face (Chakra Petch, caps) only for titles, tabs and big buttons; mono for every number, id, address, label and badge; sans for prose.
5. **Labels are tiny:** 9-10px, uppercase, letter-spacing .12-.22em, `--muted`.
6. **Danger is always reachable:** if the app can change real state, the `stop-button` lives in the topbar and breathes while armed.
7. **Honesty chips:** state the tool's hard limits next to the data (`boundary-chip`).
8. **Empty states instruct:** headline + the exact action that fills the panel.

## Layout recipe
`app-shell` (topbar · tab-bar · main · status-rail) → inside `.main` a `.cols` grid (1.55fr / 1fr, stacks under 1080px) of `panel`s. Analytics view: `kpi-tiles` row, then `.charts-2` pairs of panels (`line-chart` + `donut-chart`, `bar-list` + list). Padding 26px page gutters, 24px between panels, 16-20px inside panels.

## Motion (GSAP, functional only)
- New row → `flashIn()` (peach wash fading out, 0.7s). State change → `pulse()` once. Armed STOP → colour yoyo 1.2s `sine.inOut`.
- Hover/press: 0.15-0.2s transitions; press = inset shadow + translateY(1px).
- Eye toggle fades all chrome over .55s to show only the eye.
- Everything is skipped under `prefers-reduced-motion` (global guard in the foundation + checks in scripts).

## Assets
`assets/rootrex.svg`, `rootrex-256.png` (logo/icon; RootreX branding, use only for RootreX itself), `eye.js` (WebGL eye, MIT, keep its header),
`gsap.min.js` (GSAP 3.12.5, GreenSock no-charge licence, see `LICENSES.txt`), screenshots for reference.

## Components
`00-foundation`, `app-shell`, `brand-wordmark`, `context-cells`, `status-chip`, `stop-button`, `tab-bar`, `panel`, `buttons`,
`data-table`, `state-indicator`, `stat-wells`, `entity-card`, `proportion-bar`, `connection-list`, `boundary-chip`, `form-field`,
`kpi-tiles`, `bar-list`, `line-chart`, `donut-chart`, `status-rail`, `empty-state`, `alerts`, `consent-gate`, `eye-background`,
`motion-recipes`. Fetch each with `get_component("ink-peach-hud/<name>")`.

## Don't
- No pure black, no hard 1px hex borders, no gradients on peach, no weights above 700, no second accent colour.
- No decorative motion (floating, parallax, confetti). No light mode.
