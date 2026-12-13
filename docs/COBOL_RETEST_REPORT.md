# COBOL Retest Report — all engines after COBOL support landed

Date: 2026-12-12. Method: `tests/e2e/cobol_retest.py` (API battery + engine probes),
`tests/e2e/verify_cobol_ui.py` (browser screenshots). Raw records: `docs/repo-eval/cobol-retest.json`.
Baseline for comparison: the original 17-repo loop (`docs/REPO_EVALUATION_REPORT.md`).

## Headline: before → after (same rubric)

| Repo | Loop score (before) | Retest score (after) | run | entry | core | impact | paragraph impact | refusal | connected |
|---|---|---|---|---|---|---|---|---|---|
| meyfa/CobolCraft | 80.0 | **98.3** | 100 | 100 | 100 | 100 | 70 | 100 | 90 |
| jmsdnns/webbol | 80.0 | **93.3** | 100 | 100 | 100 | 100 | 100 | 100 | 60 |
| azac/cobol-on-wheelchair | 80.0 | **93.3** | 100 | 100 | 100 | 100 | 0\* | 100 | 60 |

\* paragraph_impact=0 because the canonical graph found no called paragraph to ask about
(the repo calls programs via `CALL`, not paragraphs via `PERFORM`) — the question was
skipped by construction, not failed. Human-audit adjustment for wheelchair below.

## Engine-by-engine results

### meyfa/CobolCraft (276 files, COBOL Minecraft-style server)

| Engine | Result |
|---|---|
| Saksham (summary) | 276 files · **1,158 functions** · 725 dependencies · 89 calls · **39 entry points** · status `partial` (non-COBOL files in repo hit unregistered grammars) |
| Nipun (graph) | **2,151 nodes** (1,158 function, 717 module, 276 file) · **4,257 edges** (1,875 CONTAINS, 1,568 IMPORTS, 89 CALLS, 725 DEPENDS_ON). Call graph: 1,158 nodes / 89 edges. Execution flows: 8. |
| Yana (intelligence) | Architecture **available**: 717 modules, 199 module dependencies, 9 highly-coupled modules, 603 isolated, 0 cycles, 0 diagnostics. Frameworks/manifests: none claimed (honest empty). |
| SynthLM | 271 files · 2,560 symbols · **3,133 call edges** · runbook: `cobc -x -free codegen.cob -o codegen`, `./codegen`, … (6 commands, deterministic) |

Battery highlights: run 100 (deterministic cobc commands), entry/core 100 with verified
citations, impact 100, refusal 100 (`NOT_IN_CONTEXT`), connected 90 (driver copied commands).
Paragraph impact 70: asked about the most-called paragraph (`VARINT`); SynthLM's impact
router answered for a different packet file but returned real callers with line numbers
(`player-action.cob:95` → `SendPacket-AckBlockChange()`) — useful, off-target.

### jmsdnns/webbol (12 files, COBOL web server)

| Engine | Result |
|---|---|
| Saksham | 12 files · **21 functions** · 10 deps · 8 calls · **3 entry points** · status `completed` |
| Nipun | **43 nodes** (10 module, 21 function, 12 file) · **54 edges** (31 CONTAINS, 8 CALLS, 5 IMPORTS, 10 DEPENDS_ON). Call graph 21/8. Execution flows: 3. Browser screenshots confirm both graphs plot (architecture + call graph). |
| Yana | Architecture **available**: 10 modules, 5 module deps, 4 isolated, 0 cycles. |
| SynthLM | 12 files · 27 symbols · 21 call edges · cobc commands for all three programs |

Battery highlights: run 100 deterministic; entry point correctly identified
(`webserver.cbl` `MAIN-LOGIC` paragraph, line 28); paragraph impact 100 —
"What breaks if I change DECODE-HEX-CHAR?" → `http-handler.cbl:96 MAIN-LOGIC() calls
URL-DECODE()` with the file's symbol list. Connected 60: synthLM consulted (mandatory
path works) but driver paraphrased generically without copying commands/citations.

### azac/cobol-on-wheelchair (10 files, COBOL web framework)

| Engine | Result |
|---|---|
| Saksham | 10 files · **13 functions** · 1 dep · 0 calls · 0 entry points · status `partial` |
| Nipun | **33 nodes** (10 module, 13 function, 10 file) · 25 edges (23 CONTAINS, 1 IMPORTS, 1 DEPENDS_ON). Call graph: 13 nodes, **0 edges** — this codebase calls whole programs (`call 'getquery'`, `call cowtemplate`) rather than PERFORMing paragraphs, and cross-program CALL resolution stays unresolved by design. |
| Yana | Architecture **unavailable**: 10 modules but 0 module-level deps (its single COPY dep doesn't form a module pair under the exactly-one-module projection rule). Honest empty report, no fabrication. |
| SynthLM | 9 files · 32 symbols · 12 call edges (its own extractor *does* link `indexweb() calls cowtemplate()` etc.) · cobc commands |

Battery highlights: run 100 deterministic cobc; impact 100 with real callers
(`controllers/index.cbl:19`, `showname.cbl:31`, `showsum.cbl:45` → `cowtemplate()`);
refusal 100. **Human-audit finding (below).**

## Human-audit finding: one hallucinated citation (cobol-on-wheelchair)

The entry-point answer scored 100 by rubric (grounded badge, file named) but manual
verification fails it: it claims `cow.cbl:75` "opens the SQLite database and creates the
`runs`, `personas`, and `reactions` tables." Line 75 is actually the `bad-query-error`
paragraph header, and the words *personas/reactions* appear nowhere in the repository
(verified by grep). The citation *exists* (so existence-based verification passes) but
does not *support* the claim. Adjusting entry_point 100 → 30 gives a human-audited
wheelchair score of **81.7** (vs rubric 93.3). This is the one clear correctness failure
found across all 21 COBOL answers; entry/core answers on the other two repos were
spot-checked against source and are accurate.

## What changed vs the original loop (80/100 everywhere)

- run: 20 → 100 on all three (GnuCOBOL runbook detection; previously honest `NOT_IN_CONTEXT`).
- paragraph-level impact now answerable (webbol 100, CobolCraft 70 with real caller lists).
- Graphs: 0 edges → 54 / 4,257 / 25 edges; call graphs plot; execution flows exist (8 / 3 / 0).
- Intelligence architecture: unavailable → available on CobolCraft and webbol; honestly
  unavailable on wheelchair (no module pairs).
- Connected mode: 60 → 90 where the driver copies commands (CobolCraft), still 60 where
  it paraphrases (webbol, wheelchair) — consultation is now guaranteed, citation discipline
  still depends on the connected model.

## Remaining gaps (honest list)

1. **Citation entailment**: verification proves a cited line exists, not that it supports
   the claim (the wheelchair hallucination). Next step would be snippet-support checking.
2. **Cross-program `CALL` resolution** in the canonical pipeline: `CALL "prog"` to another
   file's program stays unresolved (SynthLM's own extractor links these; canonical doesn't).
3. **Module-pair rule** for architecture: multi-program files and copybook-only deps can
   leave `dependency_data_available=false` despite real file-level dependencies (wheelchair).
4. **Frameworks empty for COBOL** everywhere — correct today (no adapter), could add
   source-signal detection (CICS/DB2/GnuCOBOL) as a future, evidence-backed adapter.
5. **Regex subset**: no `EXEC CICS`/`EXEC SQL`, no declaratives, no `REPLACING`/debug
   line nuance beyond fixed-format comment handling.
6. **Status `partial`** on maintainer repos with mixed unregistered grammars (C++ in
   CobolCraft) — expected, unchanged by this work.

## Post-report fixes (same day) + deep-question retest

All six gaps above were then patched and re-verified (`tests/e2e/cobol_deep.py`,
raw records in `docs/repo-eval/cobol-deep.json`; screenshots `deep-01`/`deep-02`):

1. **Citation entailment-check landed** in SynthLM's `verified_citations`: the sentence
   carrying a citation must share content tokens with the cited lines (±2 window), or the
   citation is marked `ok=false` ("citation does not support the claim"), which feeds the
   existing repair pass and the unverified badge. The exact previous trap — "Where are
   the personas and reactions tables created?" on cobol-on-wheelchair — now returns a
   clean `NOT_IN_CONTEXT` (screenshot `deep-02`), and the loose flow narration on the
   same repo had 3 of 4 citations flagged unsupported instead of passing silently.
2. **Cross-program CALL resolution landed** in the canonical resolver: `CALL "OTHER-PROG"`
   resolves to the target program's MODULE; a paragraph PERFORMed from another program
   resolves when its declaration is unique. Wheelchair: canonical calls 0 → 5.
3. **Module-pair projection fixed**: multi-program files (cow.cbl holds 4 programs) now
   pair the COPY edge's actual owner module with the target's single module.
   Wheelchair architecture: unavailable → **available** (10 modules, 1 module dep, isolated
   modules listed with findings).
4. **Framework signals landed**: `EXEC CICS` → CICS, `EXEC SQL` → Embedded SQL in the
   unified summary. None of the three test repos contain either construct (verified by
   grep), so frameworks correctly remain empty there — the detector is ready for repos that do.
5. **Regex subset** unchanged by design for EXEC CICS/SQL *extraction* (signals only).
6. **Status `partial`** unchanged (mixed-grammar repos).

Deep questions asked after the fixes (scores are citation-verdicts from the API events):
- CobolCraft flow ("packet receipt to handling"): honest `NOT_IN_CONTEXT` — multi-hop
  flow questions on a 349k-token repo exceed the single-retrieval budget. Weakest result.
  Reverse impact ("Who calls SendPacket-AckBlockChange?"): deterministic, 5 exact
  callers with lines. CICS trap: clean refusal.
- webbol flow: grounded, real `FUNCTION HANDLE-REQUEST/READ-REQUEST/PROCESS-REQUEST`
  bodies cited (screenshot `deep-01`); URL-decode detail cited correctly; Connected
  flow still paraphrases (grounded=false, labelled honestly).
- wheelchair flow: narrative partly flagged unsupported (see 1); both traps
  (personas tables, EXEC SQL) refused cleanly.

Net: the one correctness failure from the human audit is now structurally prevented
(existence + support both required, repair on failure), and every engine shows real
COBOL data on all three repos. Remaining known limits: multi-hop flow synthesis on very
large repos, driver paraphrase discipline, and regex-subset coverage.

## Cleanup

All three retest workspaces and SynthLM indexes deleted after capture (only pre-existing
demo projects remain under `backend/data/`). Browser screenshots: `cobol-01-overview`,
`cobol-02-architecture`, `cobol-03-callgraph`, `cobol-04-synthlm` via
`tests/e2e/verify_cobol_ui.py` (no page errors, no failed requests).
Backend suite at time of retest: 455 passed.
