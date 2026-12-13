# Navigation standard audit — CodeAtlas Intel UI

Date: 2026-12-12
Scope: Landing, Upload/Import, Dashboard sidebar views, SynthLM internal tabs.

## Standard options checked

| # | Standard option | Needed here? | Before | Decision / status |
|---|---|---|---|---|
| 1 | Back to the previous page/view from a visible top control | Yes — sidebar navigation replaces the current view, so users need an explicit way back | Missing in Dashboard. Upload had a back button; Dashboard only had Home/Logo exits | **Implement:** Back/Forward at top-left of Dashboard header, labelled with the destination |
| 2 | Forward after going back | Yes — pair to Back, standard browser pattern | Missing | **Implement** with Back |
| 3 | Disabled state when no previous/next page exists | Yes — prevents dead clicks | N/A | **Implement:** buttons disabled at stack ends, with destination in `aria-label`/`title` |
| 4 | Current-location breadcrumb | Yes — sidebar is long; users need orientation | Header showed `Workspace / synthlm` as plain text | **Implement:** `Workspace` is clickable (goes to Overview); current section marked `aria-current="page"` |
| 5 | Home / landing escape | Yes | Present twice (logo button + sidebar "Landing page") | Keep; no duplicate needed |
| 6 | Switch/import another repository | Yes | Present in sidebar active-repository card | Keep |
| 7 | Active navigation state | Yes | Present (`aria-current="page"`, gold marker) | Keep |
| 8 | Keyboard back/forward (`Alt+←` / `Alt+→`) | Yes — matches browser muscle memory | Missing; browser Alt+Arrow could leave the SPA | **Implement**, ignored while typing in inputs |
| 9 | Scroll restoration on Back/Forward; new pages start at top | Yes — long pages (SynthLM, Source) lose place otherwise | Missing | **Implement** in Dashboard history entries |
| 10 | Mobile navigation open/close + `Escape` | Yes | Present | Keep |
| 11 | Previous app screen from Dashboard root (Landing → Upload → Dashboard) | Yes — "last page" can be outside the Dashboard | Dashboard Back stack starts at Overview; exits were Home/Import only | **Implement:** at the first Dashboard entry, Back exits to the previous app screen |
| 12 | Preserve in-progress view state when leaving and returning | Yes for SynthLM chat | Was broken: tab switch unmounted SynthLM and lost the conversation | **Done:** SynthLM stays mounted (hidden) after first visit |
| 13 | Peer tabs for sibling sections (SynthLM Ask/Repository/Model/Connect) | Yes, already present as visible tabs | Present | Keep as tabs; they are peers, not a page stack, so no separate Back needed |
| 14 | URL deep links / browser-history sync | Desirable later | App is state-based (`App.tsx` screen state, no router) | **Deferred:** a router migration is out of scope for this fix; in-app history covers the reported problem |
| 15 | Recent-pages / jump menu | No | Sidebar lists every destination permanently | **Skipped:** redundant with the sidebar |
| 16 | Focus announcement after navigation | Nice to have | Header/breadcrumb update in DOM | **Skipped for now:** destination-labelled Back/Forward plus breadcrumb covers orientation; revisit if screen-reader testing asks for it |

## Assumptions

- "Last page" means the previous view in visit order, including the app screen before the Dashboard — not a fixed parent page.
- Visiting the same sidebar item twice does not create two history entries.
- Choosing a new destination after Back discards the Forward branch (standard browser behaviour).
- The existing clavicule theme (`cv-icon-button`, `cv-kicker`) is reused; no new colours or components.
