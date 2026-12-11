# Analyzer progress

## M0 — contracts and environment

**Engineering gate passed; human contract review pending.** Baseline: `main` at `c1adb10`. No production call sites changed. The v2 models can be imported without `app.config`, FastAPI, SQLite, NetworkX or filesystem writes.

| Deliverable | Location |
|---|---|
| Strict wire types, discriminated fact payloads and recursive instructions | `backend/app/analysis/{__init__,contracts}.py` |
| Original-byte maps, stable identity/fingerprints, semantic integrity, schema exporter | `backend/app/analysis/{source,identity,validation,export_schema}.py` |
| Generated bundle and graph schemas, labeled mock artifacts, proposed handoff contract | `contracts/{analysis-bundle-schema.json,graph-schema.json,sample-bundle.json,sample-graph.json,README.md}` |
| Fictional fixture sources (read as bytes) | `backend/tests/fixtures/analyzer/contract/{main.py,client.js,Worker.java}` |
| Contract, identity, evidence, sample, drift/import-isolation and grammar checks | `backend/tests/analyzer/{test_contracts,test_identity,test_source,test_samples,test_schema_drift,test_grammar_compat}.py` |
| Existing environment versions used for reproduction; no packages installed | `backend/requirements-dev.txt` |

**Decisions exercised.** The mock source bundle contains 3 files, 10 nodes, 8 edges, 8 facts and 21 capability records. There are two distinct Java `count` overloads. Python `choose` calls `double` on lines 7 and 9: one resolved edge preserves both sites and both byte ranges. A missing binding for `helpers` targets an unknown placeholder rather than a confirmed external library. The graph mock adds two labeled blocks and three edges, keeps the source snapshot reference and has a separate fingerprint. See `contracts/README.md` for the proposed wire additions and identity limits.

**Verification** (from `codered/backend/`, Python 3.12.10 in the existing `~/Coding/.venv`):

| Exact command | Outcome |
|---|---|
| `../../.venv/bin/python -m app.analysis.export_schema` | Exit 0; generated both schemas from producer models. |
| `PYTHONPATH=. ../../.venv/bin/python tests/analyzer/test_samples.py --write-samples` | Exit 0; regenerated both mocks from manual labels and checked their byte-backed integrity. |
| `../../.venv/bin/python -m app.analysis.export_schema --check` | Exit 0; no drift. Non-writing behavior on missing/stale files also tested. |
| `../../.venv/bin/python -m pytest --collect-only -q tests/analyzer` | 101 tests collected. |
| `../../.venv/bin/python -m pytest -q tests/analyzer/test_grammar_compat.py` | 6 passed: Python, JS, JSX, TS, TSX, Java. Local wheel parse and grouped query matches only. |
| `../../.venv/bin/python -m pytest -q tests/analyzer` | **101 passed, 0 failed, 0 skipped**. Includes independent Draft 2020-12 validation, malformed payloads, fingerprint drift, invalid ownership/candidates/sites, exact source bounds and isolated imports. |

During review a focused probe showed Pydantic's strict float input could still convert a Python `Decimal` to a JSON number. Literal payloads now check JSON scalar types before validation; the regression is in the final suite. No application smoke run: it writes to SQLite and repository directories and is not an M0 test.

**Scope and remaining limits.** New files only; no dependency installation or runtime requirements edit. The working tree already contained modified `backend/requirements.txt` and untracked instructions/spec documents. `backend/app/fuckaround.py` was present at the initial check and absent on a later status check; no M0 operation targeted it. Nothing staged or committed.

M0 demonstrates a contract, not parsing accuracy, semantic language coverage, target-directory safety or deployment portability. Exact evidence verification needs original UTF-8 bytes. Source fingerprints depend on producers supplying all analysis-affecting inputs. Grammar ABI/query results apply to the pinned development combination only. No consumer integration or teammate sign-off has been tested or claimed.

**Handoff before M1.** Nipun: review graph provenance, placeholder/edge semantics and ordered control IR. Yana: review root/hint inputs, capability overrides, skipped-input policy and metadata redaction. Both: confirm the v2 proposals against the mocks. After separate authorization, M1 would supply deterministic, budgeted inventory/detection over an approved root, with ignore, special-file, containment and byte-accounting tests.

## M1 — repository scanner and language detection

**Engineering gate passed.** Baseline: `saksham/source-analyzer` at `1049444`; the existing `.gitignore` edit was present before M1. Five files added: `backend/app/analysis/{options,languages,scanner}.py` and `backend/tests/analyzer/{test_detection,test_scanner}.py`. Modified `backend/requirements-dev.txt` to pin the already-installed `pathspec==1.1.1` for the standalone analyzer, and this progress log. No installs, upgrades, changes to shared contracts or application integration. No commits or pushes.

### Consumer interface

```python
from pathlib import Path
from app.analysis.options import AnalysisOptions
from app.analysis.scanner import scan_repository

options = AnalysisOptions(languages=("JavaScript", "TypeScript"))
with scan_repository(Path("approved-repo"), options) as scan:
    for item in scan.files:
        record = item.record             # Validated M0 FileRecord, parseStatus="pending"
        data = item.source.data          # Original bytes; item.source.span() uses these bytes
        variant = item.detection.grammar_variant
    print(scan.stats, scan.diagnostics)
```

`scan.files` is a one-shot iterator, ordered by repository-relative POSIX path. The context closes descriptors on exhaustion, early exit or caller error. Consumers can keep records without keeping source buffers. Counts and diagnostics describe only the work consumed. Invalid options raise validation errors; invalid/unopenable roots raise exceptions. Isolated entry errors produce bounded M0 `Diagnostic` records; `diagnostic_counts` includes suppressed examples. No parser or grammar registry is consulted.

`AnalysisOptions.model_dump(mode="json")` supplies the options map for M0's `source_snapshot_id`: includes defaults, deduplicates and sorts language filters, preserves rule order, and contains no root path. A future snapshot producer must also supply implementation versions and relevant skipped-input/policy state.

### Detection mappings

| Canonical language | Extensions → grammar variant | Other detection |
|---|---|---|
| Python | `.py .pyi .pyw` → `python` | `SConstruct`, `SConscript`; `python`, `python2/3` with optional numeric version suffix |
| JavaScript | `.js .mjs .cjs` → `javascript`; `.jsx` → `jsx` | `node`, `nodejs` |
| TypeScript | `.ts .mts .cts` → `typescript`; `.tsx` → `tsx` | Includes `.d.ts` |
| Java | `.java` → `java` | |
| C | `.c` → `c` | |
| C++ | `.C .cpp .cc .cxx .hpp .hh .hxx` → `cpp` | Uppercase `.C` is significant |
| C# | `.cs` → `c_sharp` | |
| Go | `.go` → `go` | |
| Rust | `.rs` → `rust` | |
| PHP | `.php .phtml` → `php` | `php` |
| Ruby | `.rb .rake .gemspec` → `ruby` | `Gemfile`, `Rakefile`, `Vagrantfile`, `Podfile`; `ruby` |
| Kotlin | `.kt .kts` → `kotlin` | `kotlin` |
| Swift | `.swift` → `swift` | `swift` |
| COBOL | `.cbl .cob .cpy` → `cobol` | |
| FORTRAN | `.f .for .ftn .f77 .f90 .f95 .f03 .f08` → `fortran` | |

`detect_language` returns canonical label, variant, method (`filename`, `extension`, `shebang`, `none`) and status (`detected`, `ambiguous`, `unknown`). Exact known filenames precede extensions; otherwise a complete first-line shebang in the bounded prefix may identify a literal interpreter, directly by absolute path or via `env` / `env -S`. No shell expansion. `.h` and `.m` stay ambiguous. Unknown/ambiguous inputs get diagnostics, not invented labels or records. Variant names are selection hints only.

### Traversal, ignore semantics and budgets

- Defaults: 2 MiB/file, 100 MiB **accepted**, 20,000 accepted files, 100,000 visited entries, directory depth 64 (root = 0), 128 MiB of actual content reads including rejects and controls, 4 KiB shebang inspection, 256 retained diagnostics. Full reads reserve one byte of headroom for an EOF probe; only returned bytes count toward the read budget.
- Enumeration charges names before sorting or exclusions. If another directory entry exists after the last slot, the scanner stops without inspecting that overflow entry or processing the incomplete directory. This avoids returning a filesystem-dependent prefix. Completed earlier records survive. Files too large for the remaining byte budget are skipped so smaller later files may fit.
- Mandatory case-insensitive build/VCS/dependency/cache, credential directory and secret filename exclusions run before opening entries. Caller exclusion patterns form a separate, higher-priority root-relative layer. Repository negations cannot bypass either. Ignore files may be `nested` (default), `root` only, or `none`.
- `.gitignore` rules are relative to their containing directory. Within a layer the last matching rule wins; a matching nested layer takes precedence over its ancestors. Matching supports leading `/`, wildcards including `**`, negation, escaping and directory-only patterns. Excluded directories are pruned: a child negation needs its parents to remain traversable. Regular `.gitignore` files are policy inputs even if a repository rule ignores their names; explicit caller exclusions can prevent reading them. Symlink/special control files are never followed.
- No Git commands, index, global excludes, `.git/info/exclude`, or Git config. Tracked files matching ignore patterns are also omitted. Matching is case-sensitive on canonical POSIX paths. Policy files are bounded UTF-8 (optional BOM), 64 KiB each and 512 active rules by default. Patterns are capped at 1,024 characters; limits on repeated stars and recursive wildcard segments restrict complex patterns. An unreadable, over-budget or unparseable regular policy skips its directory rather than scanning potentially ignored content.

### Safety boundary

The scanner opens each root component and descendant directory using POSIX no-follow directory descriptors; it rejects `..` roots, symlinks, nonregular entries, multiply linked regular files and different-device descendants. Source and control opens are read-only. It verifies identity/type after open and checks actual EOF, size, link count and timestamps for complete reads. It never executes or imports a target, rewrites content, normalizes newlines or replacement-decodes failed UTF-8. A binary-control-byte heuristic and UTF-8 validation apply to the entire accepted file. The same bytes supply the SHA-256, line count and future coordinates.

This assumes an approved, stable local tree. Descriptor checks narrow races; they do not create an atomic snapshot, pin directory ancestry against concurrent renames, detect same-device bind mounts or constrain a malicious filesystem. Filename exclusions cannot detect secrets embedded in otherwise allowed sources. UTF-8-valid binary data without disallowed controls can pass the heuristic. The OS may update access times on reads. Windows traversal is not implemented; OS-level sandboxing and reproducibility under concurrent mutation are outside this gate.

### Verification and observed inventory

Commands from `backend/`, using the existing development interpreter:

| Exact command | Outcome |
|---|---|
| `../../.venv/bin/python -m pytest -q tests/analyzer` (baseline) | 101 passed, 0 failed, 0 skipped |
| `../../.venv/bin/python -m app.analysis.export_schema --check` (baseline and final) | Exit 0; neither schema drifted |
| `../../.venv/bin/python -m pip show pathspec` | Already installed: 1.1.1; matching API checked against Context7 and the installed implementation |
| `../../.venv/bin/python -m pytest -q tests/analyzer/test_scanner.py tests/analyzer/test_detection.py` (final) | 89 passed, 0 failed, 0 skipped |
| `../../.venv/bin/python -m pytest --collect-only -q tests/analyzer` | 190 collected |
| `../../.venv/bin/python -m pytest -q tests/analyzer` (final) | **190 passed, 0 failed, 0 skipped** |

An intermediate focused run failed one new test: `*` followed by `!*/` incorrectly pruned a directory containing its own ignore policy. Matching now distinguishes the current entry's type from matches on ancestors. Regression coverage includes both reincluding a directory and leaving its children excluded.

Reproduce the actual inventory over the controlled M0 source directory (no sample JSON input):

```sh
../../.venv/bin/python -c 'from pathlib import Path; from app.analysis.scanner import scan_repository
with scan_repository(Path("tests/fixtures/analyzer/contract")) as scan:
    for item in scan.files:
        print(item.record.model_dump_json(), item.detection.grammar_variant)
    print(scan.stats)'
```

| Path | Language / variant | Bytes | Lines | SHA-256 |
|---|---|---:|---:|---|
| `Worker.java` | Java / `java` | 99 | 4 | `1a0997ceb3e8f136d0e7aa15fca54bd1a55998f4a5d17d721e2a2244335a2241` |
| `client.js` | JavaScript / `javascript` | 64 | 3 | `46e27d128a49eb3af3032521facbf393c9bf1f1d50be11a0326a7d86ea37ca9b` |
| `main.py` | Python / `python` | 182 | 10 | `fbf1016a0a2795920b122b1867837f925aa603f43ec75576c495919cd8f8c8d1` |

All three were detected by extension and are `pending`. Three visited, three accepted, 345 bytes read/accepted, zero diagnostics. Temporary-fixture tests also cover different creation orders and absolute roots, immutable source contents/mtimes, no opens of excluded names, missing/replaced/growing/shrinking files, directory swaps, FIFOs and sockets. Application smoke tests were not run; application code was not changed.

**Handoff:** the future parser can consume `item.source.data` and `item.detection.grammar_variant` directly. Yana still supplies the approved root; Nipun has no schema migration. M0 human contract review remains pending. Stopped at M1; M2 is not implemented.

## M2 — parser registry, queries and adapters

**Engineering gate passed.** Baseline on `saksham/source-analyzer` at `1049444` included the uncommitted M1 implementation and the earlier `.gitignore` edit. M2 adds a standalone, one-scan parsing inventory. The M0 schemas, M1 scanner, application parser and production call sites were not changed.

| Files added | Responsibility |
|---|---|
| `backend/app/analysis/{parsers,syntax}.py` | Lazy `(variant, backend)` registry, availability/version metadata, validated updated file record, Python AST and Tree-sitter strategies, source-backed recovery regions |
| `backend/app/analysis/query.py`, `backend/app/analysis/queries/{python,ecma,java}.scm` | Package-relative query resources and grouped capture spans |
| `backend/app/analysis/{adapters,pipeline}.py` | Typed local adapter interface, parse-only fallback and tree-free parsing inventory |
| `backend/tests/analyzer/{test_parsers,test_queries,test_pipeline}.py` | 36 tests of parsing, recovery, query compatibility, adapters and the integrated pipeline |
| `backend/tests/fixtures/analyzer/parsing/{Worker.java,broken.py,client.js,lib.rs,main.py,typed.ts,view.jsx,view.tsx}` | Controlled eight-file input, including intentionally invalid Python |

M2 diff: 19 new files and an append to this log. No dependencies installed, upgraded or newly declared. No commit or push.

### Interfaces and selection

```python
from pathlib import Path
from app.analysis.pipeline import parse_repository

inventory = parse_repository(Path("approved-repo"))
for row in inventory.files:
    print(row.record.path, row.parser.variant, row.backend_used, row.record.parseStatus)
```

`parse_repository(root, options, *, parsers, adapters, queries)` accepts optional registries and a query engine. It consumes one M1 context-managed stream. Each file's live `ParseResult` contains the updated M0 record, `ParserInfo`, original `SourceBytes`, backend payload, diagnostics and `recovery_regions`. Only metadata, M0-compatible capabilities, local extraction output and bounded diagnostics survive in `ParsingInventory`. `model_dump_json()` on that inventory does not contain source bytes or native trees. It is an internal report, not an `AnalysisBundle`.

For a consumer working **within one file's lifetime**:

```python
from app.analysis.parsers import ParserRegistry
from app.analysis.query import DECLARATIONS, QueryEngine
from app.analysis.scanner import scan_repository

registry, queries = ParserRegistry.core(), QueryEngine()
with scan_repository(Path("approved-repo")) as scan:
    for item in scan.files:
        parsed = registry.parse(item)
        if parsed.backend_used == "tree_sitter" and parsed.payload is not None:
            groups = queries.run(parsed, DECLARATIONS[parsed.parser.variant])
            # Each match keeps its @definition and @name source references together.
```

- `registered()` lists keys without loading wheels; `availability(variant, backend)` initializes on demand and returns metadata, or `None` for an unknown key. `register(language, variant, backend, factory, recovery=...)` rejects duplicates. Register trusted factories before use; a new registry retries any previously unavailable grammar. Explicit `parse(item, backend=...)` runs only that backend.
- Python selects `python_ast` first. Both AST and Tree-sitter receive the exact scanner byte object. Python encoding declarations are restricted to UTF-8 spellings or BOM-free, ASCII-only inputs declaring ASCII. AST node byte columns map back to M0 offsets, including first-line BOM, CRLF, multibyte characters and bare CR. CPython may try to open its diagnostic filename on errors; the empty filename cannot resolve to a source file.
- Only an AST syntax rejection requests Tree-sitter recovery. Its diagnostic survives; a returned recovery tree is always `partial`, even when that grammar accepts the construct. If recovery is unavailable, the attempted AST parse is `failed`; a wholly unregistered/unavailable/incompatible primary parser is `unsupported`. Other parser exceptions are diagnosed, without speculative fallback.
- Tree-sitter checks the root error flag, visits damaged branches, and records `ERROR` spans and zero-width missing-token anchors. After 16 marked regions a whole-file warning conservatively covers remaining damage. AST syntax diagnostics cite physical lines rather than unreliable error columns. An adapter must account for anchors at boundaries; unmarked spans in a recovered tree are not a semantic guarantee.
- A query compiles against the actual tree language and declared variant. Grammars and privately held compiled queries are reusable; native parsers and cursors are per operation. Probes report at most 256 groups, failing explicitly on overflow; the binding materializes native match results before that output check. A query problem does not downgrade a clean syntax parse.
- `AdapterRegistry.register(variant, backend, adapter)` selects a `LanguageAdapter` only for usable syntax. `extract(parsed, queries)` returns local nodes, edges and typed facts; `capabilities(parsed)` declares semantic support. The shipped fallback returns empty local output and all six semantic capabilities `unsupported`. Query match counts are **probe results**, not extracted definitions. Grammar availability, per-file parse status and per-file capabilities are separate fields.

### Verified environment and declaration probes

Python AST: CPython **3.12.10**. Tree-sitter Python binding: **0.27.0** (Context7 documentation for that version and the installed API checked). `grammar_version` identifies the grammar wheel version for Tree-sitter, or interpreter version for AST.

| Variant | Installed grammar wheel | ABI | Shipped query |
|---|---|---:|---|
| `python` (explicit or recovery) | `tree-sitter-python` 0.25.0 | 15 | `python.scm` |
| `javascript`, `jsx` | `tree-sitter-javascript` 0.25.0 | 15 | `ecma.scm` |
| `typescript`, `tsx` | `tree-sitter-typescript` 0.23.2 | 14 | `ecma.scm` |
| `java` | `tree-sitter-java` 0.23.5 | 14 | `java.scm` |

All six variant-specific compilations and executions passed. Tests checked two manually labeled name/declaration pairs per variant using original UTF-8/CRLF ranges from a different working directory. Missing, invalid and wrong-variant resources, AST/query mismatch and query overflow have distinct diagnostics.

### Verification and observed output

Commands from `backend/` in the existing environment:

| Exact command | Result |
|---|---|
| `../../.venv/bin/python -m pytest -q tests/analyzer` (before M2) | 190 passed, 0 failed, 0 skipped |
| `../../.venv/bin/python -m app.analysis.export_schema --check` (before and after M2) | Exit 0; no schema drift |
| `../../.venv/bin/python -m pytest -q tests/analyzer/test_parsers.py tests/analyzer/test_queries.py tests/analyzer/test_pipeline.py` | 36 passed, 0 failed, 0 skipped |
| `../../.venv/bin/python -m pytest --collect-only -q tests/analyzer \| tail -n 1` | 226 collected |
| `../../.venv/bin/python -m pytest -q tests/analyzer` (final) | **226 passed, 0 failed, 0 skipped** |

An intermediate range test assumed a function following an invalid JavaScript initializer was a sibling. The installed grammar instead used it as part of the initializer. The corrected fixture puts the intact declaration first and checks the actual error byte independently. Other tests exercise a clean secondary tree after an AST failure, BOM/CRLF byte identity, missing optional wheels, isolated parser/cursor state, per-file resource release, no target writes or execution, one source open per file, and identical serialized inventories under two absolute roots.

Reproduce the observed inventory without running any fixture:

```sh
../../.venv/bin/python -c 'from pathlib import Path; from app.analysis.pipeline import parse_repository
r = parse_repository(Path("tests/fixtures/analyzer/parsing"))
for f in r.files:
    print(f.record.path, f.record.language, f.parser.variant, f.backend_used, f.record.parseStatus, [d.code for d in r.diagnostics if d.file == f.record.path])'
```

| Path | Language / variant | Backend used | Parse status | Diagnostics |
|---|---|---|---|---|
| `Worker.java` | Java / `java` | `tree_sitter` | `parsed` | — |
| `broken.py` | Python / `python` | `tree_sitter` | `partial` | `PY_SYNTAX` line 1 `[0,13)`; `TS_MISSING` at `[11,11)` |
| `client.js` | JavaScript / `javascript` | `tree_sitter` | `parsed` | — |
| `lib.rs` | Rust / `rust` | none | `unsupported` | `GRAMMAR_UNREGISTERED` |
| `main.py` | Python / `python` | `python_ast` | `parsed` | — |
| `typed.ts` | TypeScript / `typescript` | `tree_sitter` | `parsed` | — |
| `view.jsx` | JavaScript / `jsx` | `tree_sitter` | `parsed` | — |
| `view.tsx` | TypeScript / `tsx` | `tree_sitter` | `parsed` | — |

**Limits and handoff.** Parsing is in-process, with M1's POSIX, stable-tree and input-size limits. Parser exceptions are isolated; there is no hard CPU/memory sandbox or native-crash isolation. The analyzer interpreter, import search path, resource package and registered extensions must be trusted; the pipeline does not add the target to `sys.path`. Syntax success does not check types, compilation or runtime behavior. Production integration must declare `pathspec` at runtime (it is currently only in `requirements-dev.txt`), preserve the verified optional wheel combination and include the `.scm` package data. No dependency or shared-contract migration was made here.

**Proposed M3, not implemented:** start with source-backed Python modules, classes and function/method definitions, lexical ownership and stable IDs; test nested functions, overload/disambiguation and exact ranges. Extend the same local adapter interface to JS/TS and Java, then build the repository symbol index from those verified local definitions. No resolver or graph work is part of this handoff.
