# SynthLM Connected mode — rules and failure cases

Date: 2026-12-12. Scope: SynthLM Ask modes, Connected LLM conversation, Model/evaluation tab, AI Tutor removal.

## Product rules

- **R1 One chat bar, one prompt.** The user asks many things through the same input. No separate Auto/Drive buttons.
- **R2 Two modes only.** `Direct` = synthLM answers alone (deterministic routes cost 0 tokens). `Connected LLM` = the user's configured larger model drives synthLM.
- **R3 The conversation is visible.** In Connected mode every exchange is shown in order: user prompt → LLM asks synthLM → synthLM answers (with citations) → … → LLM final answer. Nothing is hidden behind a spinner.
- **R4 synthLM is the only reader of the repo.** The larger model never receives the raw repository; it receives synthLM's cited answers and compact briefs.
- **R5 Bounded grilling.** At most 6 synthLM calls per user prompt. Repeated sub-questions stop the loop instead of burning calls.
- **R6 Never an empty final answer.** If the driver stalls, closes out, or repeats itself, the user still gets either a forced closing answer built from synthLM's cited findings, or an honest `NOT_IN_CONTEXT`.
- **R7 Citations are verified or labelled.** Every `path:line` is checked against the index. Unverified claims are marked, never presented as grounded.
- **R8 Deterministic truth passes through.** Run/setup/impact/structure/author questions are answered from manifests and the call graph with 0 model tokens, including when the driver LLM asks them.
- **R9 No AI Tutor.** The old tutor view, tab, API client method, backend route, and tutor service are removed. SynthLM is the only chat surface.
- **R10 Honest numbers.** The Model tab shows the shipped model's real training and evaluation record — including weak spots (command exact-match n=3, overview on unseen repos) — with sample sizes next to every rate.

## Likely failure cases (all must pass)

Backend (`backend/tests/test_synthlm.py`, run in the 3.12.10 container):

| ID | Failure simulated | Expected behaviour |
|---|---|---|
| F1 | Legacy AI Tutor called: `POST /api/projects/{id}/chat` | 404, feature gone |
| F2 | Removed pipeline called: `POST .../synthlm/pipeline/stream` | 404, single Connected feature only |
| F3 | Connected mode, no LLM configured | `error` event `stage=config`, instructive message, no hang/crash |
| F4 | Connected LLM unreachable (bad base URL) | `error` event `stage=big-llm` |
| F5 | Driver asks the same sub-question repeatedly | Loop stops at ≤6 SLM calls; final answer synthesized from cited findings, grounded |
| F6 | Driver returns empty closing turn | Fallback findings answer, non-empty, grounded |
| F7 | Driver asks a run/setup question ("how do I run this?") | synthLM deterministic answer carries the real manifest command; 0-token route |
| F8 | Subagent provider selected | `packet` event with prompt, `done`, no provider call |
| F9 | Ollama offline in Direct mode | Streamed `error` event, not HTTP 500 |
| F10 | Model invents a citation | One repair pass; if still bad, labelled unverified |
| F11 | Report endpoint | Contains before/after kinds, unseen (95 q / 10 repos), live probe, and full training record (loss 1.94→0.32, 29.93M trainable) |
| F12 | Unknown project / empty question / bad budget | 404 / 422 as before |
| F13 | Engine isolation | `app.synthlm` imports neither the (removed) tutor nor the other engines |

Frontend (`tests/e2e/verify_connected.py`, live app):

| ID | Check | Expected |
|---|---|---|
| N1 | Search dashboard + SynthLM for "AI Tutor" | Absent everywhere |
| N2 | Mode selector | Exactly `Direct` and `Connected LLM` — no Auto/Drive |
| N3 | Connected: "how do I run this project locally?" | Visible LLM→synthLM exchanges in trace; synthLM step contains a real command; final answer non-empty |
| N4 | Direct deterministic starter still works | 0-token route, grounded |
| N5 | Model tab | Training loss `1.94 → 0.32`, `29.93M`/`1.73%`, unseen `86.3%` of 95, per-kind symbol row (34 → 94.1% path) visible |
| N6 | 1024px width | No horizontal overflow |

Gates: backend suite green in `python:3.12.10-slim`; `npm run build` green; Playwright N1–N6 green; Impeccable detector clean on changed UI.
