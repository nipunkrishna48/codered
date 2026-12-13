# Decision — top Back/Forward navigation

Outcome: users can step back to the last page/view from the top of the Dashboard, and forward again, without losing work.
Artifact / state / risk: existing React app, scoped fix, reversible.
In scope: Dashboard Back/Forward, clickable breadcrumb, Alt+Arrow shortcuts, scroll restore, previous app screen at Dashboard root, SynthLM tab persistence (done).
Out of scope: router/URL deep-link migration, recent-pages menu, keep-alive for every view.
Constraints: existing clavicule theme only; no new dependencies; app remains state-based.
Core gates:
- G1 understand: REA-style code inspection of App/DashboardShell/SynthLMView -> evidence in docs/NAVIGATION_AUDIT.md
- G3 decide: small in-memory history stacks in App + DashboardShell (no router) -> smallest complete change
- G4 minimal: reuse `cv-icon-button`/`cv-kicker`; skipped: URL sync, recent menu
- G5 design: impeccable audit -> destination labels, disabled states, keyboard support, focus-visible theme
- G7 verify: `npm run build`, backend suite already green, Playwright pass for back/forward/breadcrumb/keyboard
Assumptions: Back means previous in visit order; same-item revisits do not push; new navigation after Back truncates Forward.
