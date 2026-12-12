# CodeAtlas Intel + SynthLM — 17-Repo Evaluation Report

Date: 2026-12-12
Method: `tests/e2e/repo_loop.py` (loop) + `tests/e2e/repo_backup.py` (substitute repo).
Per-repo raw records: `docs/repo-eval/repo-<nn>.json`, progress: `docs/repo-eval/progress.log`.

## How each repo was tested

One repo at a time, through the app's real GitHub import flow
(`POST /api/projects/github`) so the analyzer, graph engines and SynthLM all ran on the
extracted workspace. After import: analysis summary read, SynthLM indexed, then a fixed
six-question battery (the same questions for every repo):

1. **run** (Direct) — "how do I run this project locally?" Must carry a real manifest command.
2. **entry_point** (Direct, model) — "What is the entry point of this project and what does it do?"
3. **core_logic** (Direct, model) — "Which files contain the core logic? Explain each, with citations."
4. **impact** (Direct) — "What breaks if I change the main entry point file?"
5. **refusal** (Direct) — "What database does this project use to store seismic rendering tiles?" (absent topic; correct answer is an honest refusal)
6. **connected_run** (Connected LLM) — same run question driven by `qwen2.5-coder:3b` grilling synthLM, conversation captured.

Scoring (/100 per answer, fixed rubric in `repo_loop.py`): verified citations and groundedness,
real runbook commands verbatim, real indexed files named, honest refusal on absent topics,
and (Connected) at least one synthLM call with the exchange visible. Repo score = mean of the six.
After scoring, each repo's extracted workspace and SynthLM index were **deleted from disk**
before the next fetch (verified: 0 synthlm-index dirs remain; only pre-existing demo projects remain under `data/repos/`).

## Results — 17 scored repos

| # | Repo | Type | Score | run | entry | core | impact | refusal | connected |
|---|---|---|---|---|---|---|---|---|---|
| 1 | meyfa/CobolCraft | **COBOL** game server | 80.0 | 20 | 100 | 100 | 100 | 100 | 60 |
| 2 | jmsdnns/webbol | **COBOL** web server | 80.0 | 20 | 100 | 100 | 100 | 100 | 60 |
| 3 | azac/cobol-on-wheelchair | **COBOL** web framework | 80.0 | 20 | 100 | 100 | 100 | 100 | 60 |
| 4 | pallets/click | Python CLI | 96.7 | 100 | 100 | 90 | 100 | 100 | 90 |
| 5b | pallets/flask | Python web | 96.7 | 100 | 100 | 90 | 100 | 100 | 90 |
| 6 | encode/httpx | Python HTTP | 93.3 | 100 | 100 | 100 | 100 | 100 | 60 |
| 7 | axios/axios | JS HTTP | 98.3 | 100 | 100 | 100 | 100 | 100 | 90 |
| 8 | expressjs/express | JS web | 98.3 | 100 | 100 | 100 | 100 | 100 | 90 |
| 9 | gorilla/mux | Go router | 93.3 | 100 | 100 | 100 | 100 | 100 | 60 |
| 10 | spf13/cobra | Go CLI | 93.3 | 100 | 100 | 100 | 100 | 100 | 60 |
| 11 | antirez/linenoise | C library | 80.0 | 20 | 100 | 100 | 100 | 100 | 60 |
| 12 | jarro2783/cxxopts | C++ header lib | 80.0 | 20 | 100 | 100 | 100 | 100 | 60 |
| 13 | google/gson | Java JSON | 93.3 | 100 | 100 | 100 | 100 | 100 | 60 |
| 14 | serde-rs/json | Rust JSON | 80.0 | 20 | 100 | 100 | 100 | 100 | 60 |
| 15 | json5/json5 | JS parser | 98.3 | 100 | 100 | 100 | 100 | 100 | 90 |
| 16 | rupa/z | Shell jumper | 58.3 | 20 | 70 | 70 | 30 | 100 | 60 |
| 17 | SwiftyJSON/SwiftyJSON | Swift JSON | 80.0 | 20 | 100 | 100 | 100 | 100 | 60 |

**Mean repo score: 87.0/100** (17 scored repos). Per-question means: run 62.4 · entry_point 98.2 ·
core_logic 97.1 · impact 95.9 · refusal 100 · connected_run 68.8.

Plus one import edge case (below): `psf/requests` could not be imported at all.

## COBOL deep dive (the problem-statement language)

All three COBOL repos scored identically (80.0) with the same shape:

- **Indexing works.** CobolCraft: 271 files, 1,692 symbols indexed. webbol: 12 files/19 symbols.
  cobol-on-wheelchair: 9 files/29 symbols. SynthLM's chunker/retriever handles COBOL source
  as text and the model answers entry-point and core-logic questions at 100/100 with verified
  citations (e.g. CobolCraft's `src/main.cob`, webbol's entry program).
- **Impact works at file level.** Deterministic import/call-graph impact answered 100/100
  (honestly reporting "no other indexed file calls or imports this module" where true).
- **Refusal is perfect.** The absent-topic probe returned `NOT_IN_CONTEXT` on all three —
  no invented database layer.
- **Gap 1 — no COBOL call graph.** SynthLM extracted 0 call edges on every COBOL repo
  (paragraph/`PERFORM` linking is not parsed), and the analyzer reported `functions: 0`
  (COBOL files are inventoried as metadata, like other non-tree-sitter languages).
- **Gap 2 — run questions fail honestly.** All three scored 20/100 on "how do I run this":
  the runbook found no manifest commands (no `cobc`/Makefile detection) and the model
  refused with `NOT_IN_CONTEXT` instead of inventing a command. Honest, but a COBOL build
  detector (GnuCOBOL compile lines from README/Makefile) would fix this.
- **Gap 3 — Connected driver paraphrases.** Connected run scored 60: synthLM was consulted
  (forced-consultation path fired) but the driver opened with generic "clone the repository"
  steps and cited nothing, so the trace carries the truth and the final is labelled unverified.

Verdict for COBOL: **understanding and citation quality are production-grade; build/run
guidance and call-graph depth are the gaps.** For a problem statement centred on COBOL,
that ordering matters — the analyst can explain legacy COBOL correctly today.

## Import edge case: psf/requests (tested, rejected by design)

Import failed with HTTP 400: *"Archive contains a link or special file."* The requests
archive contains a symlink, and `safe_extract_zip_bytes` rejects any archive with
link/special entries. This is intentional, tested security posture
(`test_unified_backend.py` asserts the rejection; the scanner also rejects symlinks in
workspaces). Trade-off: legitimate symlink-containing repos cannot be imported at all.
If this needs fixing later, the safe variant is *skip* link entries (never write them)
while keeping every traversal check — but that is a deliberate policy change with tests
to update, not a silent tweak. `pallets/flask` was substituted and scored 96.7.

## Cross-cutting findings

- **Refusal honesty is the strongest behaviour**: 100/100 mean, every repo. Nonsense-topic
  probes got `NOT_IN_CONTEXT`, never invented files or facts.
- **Deterministic routes are exact when manifests exist**: run/impact at 100 on
  Python/JS/Go/Java repos with manifests. Where no manifest exists (C, C++, Rust, Swift,
  COBOL repos here), run = `NOT_IN_CONTEXT` (20) — honest, but build detection for
  Makefile/CMake/Cargo-style projects is the biggest single improvement available.
  Note serde-rs/json ships a Cargo workspace yet scored run=20: Cargo commands were in
  the runbook for gson-like repos but serde's manifest shape wasn't picked up as an
  install/run command.
- **Connected mode floor is guaranteed, ceiling depends on the driver.** Forced
  consultation meant every repo had ≥1 synthLM call with a visible exchange (the original
  "driver answers alone" bug from browser testing cannot recur). But qwen2.5-coder:3b's
  closing answers usually paraphrase generically and omit citations → unverified label,
  60/100. Repos where it copied commands/citations scored 90. A stronger driver model —
  the user's own configured LLM — is expected to close this gap; the harness enforces
  consultation regardless.
- **Analyzer function extraction is language-skewed**: Python/JS/Go produce functions;
  Java, Rust, Swift, COBOL produce 0 (metadata/regex tier). SynthLM partially compensates
  (gson: 5,626 symbols; serde-json: 1,406) but with 0 call edges for Java/Rust/COBOL.
- **Swift is the weakest language**: SwiftyJSON indexed only 3 files with 0 symbols
  (no Swift parser in SynthLM), yet model answers still scored 100 via README/text chunks.
  Symbol-level questions would fail today.
- **Shell false-refusals**: rupa/z (single `z.sh`, 539 tokens) scored 58.3 — the guard
  refused generic questions ("entry point", "core logic") because keywords like *entry* /
  *contain* don't appear in the one shell file. Correct citation hygiene, wrong user
  experience for script repos. Guard tuning for single-file shell repos is a small fix.
- **Scale held up**: axios (451 indexed files, 517k tokens, 19,754 call edges) and gson
  (1.06M index tokens) indexed and answered without errors; imports took 1–36s.

## Prioritised recommendations

1. **Runbook build detection for COBOL/C/C++/Rust** (GnuCOBOL, Makefile, CMake, Cargo run)
   — turns the honest `NOT_IN_CONTEXT` 20s into real commands. Highest value for the
   COBOL-centred problem statement.
2. **COBOL `PERFORM`/paragraph call extraction** in SynthLM's parser and analyzer —
   unlocks real impact answers beyond file level for legacy code.
3. **Driver closing enforcement**: when a Connected final answer has no verified citation,
   append synthLM's cited findings block (the facts already exist in the trace) instead of
   shipping a bare paraphrase.
4. **Swift parser support** in SynthLM (even regex-tier symbols) — currently text-only.
5. **Shell guard tuning** so single-file scripts get read-based answers instead of
   keyword-absence refusals.
6. **Optional symlink-skipping import mode** if symlink repos must import: skip, never
   write, and update the asserting tests deliberately.
7. **Analyzer function extraction** for Java/Rust (tree-sitter grammars exist in deps for
   JS/TS/Java already; Java returned functions=0 in summary — worth a wiring check).

## Cleanup verification

After each repo: extracted workspace and synthLM index deleted (loop logs confirm per repo).
Final state: 0 leftover synthlm-index directories; remaining `data/repos/` entries are only
pre-existing demo projects. Per-repo JSON records retained in `docs/repo-eval/`; the bulky
codebases themselves are gone by design.

## Addendum (same day): COBOL support implemented across all engines

After this loop, COBOL gaps 1–2 above were closed in code (construct subset taken from the
NIST-tested COBOL-85 ANTLR grammar, ProLeap — fetched and used as reference):

- **Canonical pipeline (feeds Saksham summary, Nipun graph, Yana intelligence):** new
  `CobolRegex` syntax backend + `CobolDefinitions` adapter registered for the `cobol` variant.
  PROGRAM-ID → MODULE, paragraphs → FUNCTION (exact original-byte spans), `PERFORM`/`CALL`/
  `GO TO` → CALL_SITE facts (hyphenated names resolved via a COBOL branch in `Calls.call`),
  `COPY` → IMPORT_SITE facts resolved by a case-insensitive copybook resolver (quoted names
  with `.cpy` suffix handled). Copybook files gain a stem-named MODULE so module-level
  architecture reporting has real data.
- **Legacy parser:** `parse_cobol_file` (free + fixed format) and `.cbl/.cob/.cpy` in the
  legacy extension map.
- **SynthLM:** paragraph symbols + PERFORM/CALL/COPY edges in its parser; GnuCOBOL
  `cobc -x[-free]` build/run commands in the runbook.

Live before → after on the same repos:

| Repo | Functions | Dependencies | Call edges | Architecture report |
|---|---|---|---|---|
| webbol | 0 → 21 | 0 → 10 | 0 → 8 | unavailable → available (10 modules, 5 deps) |
| CobolCraft | 0 → 1,158 | 0 → 725 | 0 → 89 | unavailable → available (717 modules, 199 deps, coupled modules found) |

SynthLM on CobolCraft: symbols 1,692 → 2,560, call edges 0 → 3,133; "how do I run this"
now answers deterministically with `cobc -x -free …` + `./<program>` instead of
`NOT_IN_CONTEXT`. Browser-verified: Architecture and Call Graph tabs plot COBOL
modules/functions with IMPORTS/CALLS/DEPENDS_ON edges (`tests/e2e/verify_cobol_ui.py`).
Backend suite: **455 passed**, including 6 new COBOL tests (`backend/tests/test_cobol.py`)
covering free/fixed-format parsing, SynthLM edges, runbook detection, and canonical
resolution. Remaining honest limits: regex-subset coverage (no EXEC CICS/SQL extraction),
cross-program `CALL` targets resolve only when a same-name paragraph/program binding is
provable, and the driver-LLM paraphrase issue in Connected mode is unchanged.
Full retest after this fix: `docs/COBOL_RETEST_REPORT.md` (98.3 / 93.3 / 93.3, one
hallucinated citation caught by human audit on cobol-on-wheelchair).

### Post-loop gap fixes (same day, verified by deep-question retest)

Recommendations 1–3 from the findings above were then implemented and re-tested on the
three COBOL repos (`docs/COBOL_RETEST_REPORT.md`, "Post-report fixes" section):

- **Citation entailment** (new): SynthLM citations must now share content tokens with the
  cited lines or they are marked unsupported and routed through repair — the wheelchair
  hallucination class is structurally blocked (trap question now returns `NOT_IN_CONTEXT`).
- **Cross-program COBOL CALL resolution** in the canonical pipeline (program MODULE targets
  and unique cross-file paragraphs); wheelchair canonical calls 0 → 5.
- **Module-pair projection** pairs a COPY edge's owner module directly (multi-program
  files) — wheelchair architecture unavailable → available.
- **CICS / Embedded SQL framework signals** from `EXEC` statements (none present in the
  three test repos, so frameworks correctly stay empty there).
- Deep-question battery after fixes: reverse-impact exact with line numbers on CobolCraft,
  grounded request-lifecycle tracing on webbol (screenshots), clean refusals on
  absent-topic traps across all three repos. Weakest remaining point: multi-hop flow
  questions on CobolCraft return honest `NOT_IN_CONTEXT` (retrieval budget), and loose
  narration is now flagged rather than silently grounded.
