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

## M3 — definition extraction and symbol indexing

**Engineering gate passed.** Baseline: 226 tests passed, no schema drift. `backend/project_intelligence/` does not exist in this checkout (verified by search), so nothing there was modified or duplicated. This milestone also lands three audit fixes needed before emitting containment: the semantic validator now rejects containment cycles and cross-endpoint evidence (`validation.py`), failed parses no longer report file-scoped parsing as `supported`, and crashed adapters are inventoried under the fallback name (`pipeline.py`). Snapshot manifests now include diagnostic counts and a truncation flag.

| Files added | Responsibility |
|---|---|
| `backend/app/analysis/{definitions,extract_python,extract_ecma,extract_java,symbols}.py` | Shared entity construction/identity occurrence handling; per-language extractors; multimap `SymbolIndex` |
| `backend/tests/analyzer/test_definitions.py` | Hand-labeled fixture expectations, ownership/identity/index/evidence/determinism tests |
| `backend/tests/fixtures/analyzer/definitions/*` (10 files) | Python/JS/JSX/TS/TSX/Java labeled sources plus recovered-Python and unsupported-Rust cases |

Modified: `adapters.py` (core registry; `LocalExtraction` moved to `definitions.py`, re-exported), `pipeline.py` (FILE-node injection, `analyze_repository`), `validation.py`, `queries/python.scm` (class pattern), M2 pipeline test expectations, progress log. No contracts, dependencies or protected components changed. No commits/pushes.

### Interface

```python
from pathlib import Path
from app.analysis.pipeline import analyze_repository

result = analyze_repository(Path("approved-repo"))
bundle, index = result.bundle, result.index   # validated AnalysisBundle + SymbolIndex
for node in index.by_name("helper"):          # all candidates, sorted by id; never auto-resolved
    print(node.qualifiedName, node.source)
```

`parse_repository(...)` keeps its M2 interface and now defaults to the core adapters, returning definition-bearing inventories. Extraction runs per file inside the single M1 scan; source buffers and trees are released per file, and the index is built only from normalized nodes/edges.

### Supported constructs (tested)

- **Python (AST):** MODULE, CLASS, FUNCTION/METHOD (incl. async, nested, decorated), PARAMETER (posonly/pos/vararg/kwonly/kwarg, annotations in extensions), first-binding VARIABLE (module/function) and FIELD (class `AnnAssign`/`Assign`, plus `self.x` instance attributes owned by the class). Reassignments, imports and lambdas deliberately produce no entities. Declaration spans start at `def`/`class`, excluding decorators (decorator names preserved in `extensions.decorators`).
- **Python recovered (Tree-sitter):** procedural tree walk extracting only declarations whose spans do not intersect damage regions; capability `partial`. In `recoverable.py`, `first` and `second` are extracted and the broken declaration is not fabricated.
- **JavaScript/JSX/TypeScript/TSX (one ECMA extractor, variant-specific grammars):** function/generator/arrow declarations, named and bound function expressions, classes (heritage/implements metadata), methods (constructor/async/generator/get/set/static), class fields (arrow-valued fields become FUNCTION), bound object methods/arrow properties, lexical VARIABLEs, TS interfaces/type aliases/enums, `method_signature`/`function_signature` overloads distinguished by parameter-type tokens. Anonymous unbound functions are scope-transparent and create no entity; plain object properties are not entities. Capabilities `partial` (coverage incomplete).
- **Java:** PACKAGE, CLASS/INTERFACE, enum-as-CLASS with CONSTANT members, record-as-CLASS with FIELD components, METHOD/CONSTRUCTOR (constructors are METHOD with `constructor: true`), FIELD, PARAMETER, local VARIABLE, modifiers/annotations/type-parameters/return-type/superclass/interfaces in extensions. Overloads distinguished by parameter-type signature tokens (never return type).

Identity reuses M0 `entity_id` with namespace = package/module + lexical owner chain, signature tokens per language, and a deterministic occurrence counter per identical key. Whitespace-only edits preserve IDs for unambiguous declarations (verified); moves/renames/reordering identical declarations may change them.

### Labeled results and demonstration

Hand-labeled expectations (133 definition entities across the 10 fixture files, excluding FILE nodes) matched extraction exactly: **precision 133/133 = 1.000, recall 133/133 = 1.000** on the labeled fixture — denominators are the labeled entities only, not general language coverage. Bundle: 143 nodes, 133 CONTAINS edges, 0 facts, validates via `validate_artifact(bundle, sources)` against original fixture bytes. Examples: `com.example.Worker.count(int)` at `Worker.java:15-18 [272,340)` vs `count(String)` at `Worker.java:20 [346,387)` — distinct IDs; `python_sample.Greeter.helper` owned by `Greeter`, `python_sample.outer.helper` owned by `outer`; three `pick` overloads at `model.ts:10-12` with distinct IDs. Dogfooding on this repository analyzes 66 files into 3,466 validated nodes (62 parsed, 2 partial, 2 unsupported).

### Capabilities and limits

Language-level: Python definitions `supported`; JavaScript/TypeScript/Java definitions `partial`; Rust (and other detected-but-unregistered languages) parsing/definitions `unsupported`. Imports/call sites/resolution/control/data flow remain `unsupported` everywhere. File overrides mark recovered/partial files. Snapshot fingerprint covers file inventory, per-variant parser availability/versions/ABI, shipped query hashes, adapter names, full options, diagnostic counts and truncation state. Known omissions: Python lambdas/comprehensions/walrus bindings, JS destructuring bindings and unbound-object methods, TS index signatures, Java anonymous-class members and enhanced-for variables (as parameters), annotation *facts* (syntax metadata only). The production `pathspec`/packaging gap from the audit is unchanged and still blocks deployment integration.

### Verification

| Exact command (from `backend/`) | Result |
|---|---|
| `../../.venv/bin/python -B -m pytest -q tests/analyzer` | 237 passed, 0 failed, 0 skipped (226 baseline + 9 definition + 2 validator tests) |
| `../../.venv/bin/python -B -m pytest --collect-only -q tests/analyzer` | 237 collected |
| `../../.venv/bin/python -B -m app.analysis.export_schema --check` | Exit 0, no drift |

**Proposed M4, not implemented:** import/call-site/annotation extraction per language on top of these definitions (Python `import`/`from`, ECMA static imports + literal `require`, Java package/imports), preserving site evidence and this index; no resolution yet.

## M3.1 stabilization + M4 — source sites (imports, calls, annotations)

**Engineering gate passed.** Baseline for this step: 237 tests passed. Integration inspection of `origin/integration/nipun-yana` at `0725077` is recorded in `docs/ANALYZER_INTEGRATION.md`; no teammate code, shared contract, dependency, frontend or legacy component was changed, and nothing was committed or pushed. The M3 section above is historical where it conflicts with the corrections below.

### M3.1 corrections (regressions in `tests/analyzer/test_stabilization.py`)

- **M2 restored:** `parse_repository(...)` again defaults to parse-only adapters (no FILE nodes, no facts, original probe counts); `test_pipeline.py` expectations were reverted to the M2 form. The public source boundary is now `analyze_repository(root, options) -> AnalysisBundle`; `analyze_repository_indexed(...)` returns `AnalysisResult(bundle, index, inventory)` for local lookup.
- **Java identity:** overload signature tokens are canonical parameter types only (annotations excluded, arrays/varargs normalized, `...`/`[]` equivalent); parameter names and return type never enter identity. Reordering overloads or renaming parameters preserves IDs; parameters of different overloads get distinct IDs via parent identity + lexical block ranges.
- **ECMAScript identity:** function identity tokens are the structural parameter tokens (names, kinds, type token streams excluding comments/strings), so trivia-only edits and parameter renames behave per M0; whitespace renames of *parameters* do not move the owning function. Single-parameter arrows, named function expressions (`expressionName` extension), and return-type annotations are recorded.
- **Ownership:** unrepresented scopes (anonymous/unbound functions, anonymous classes, lambdas, Java anonymous-class bodies) no longer donate declarations to an outer owner — nested declarations inside them are omitted rather than mis-owned. Distinct ECMAScript/Java lexical blocks get deterministic block ordinals (range-based extensions), `SymbolIndex.scope_of/by_scope` distinguishes same-name block variables, and `var` is function-scoped. Python receivers follow the actual first parameter name (excluding `staticmethod`/`classmethod`), `global`/`nonlocal` redirects suppress local bindings, and decorator/call-target text is name/attribute-only (never unparsed arbitrary expressions or string constants).
- **Recovery:** Tree-sitter Python recovery is gated by the new `python_definitions.scm` query plus damage-range pruning; only `module/function/class/simple parameters` are claimed for recovered files.
- **Validation/fingerprint:** per-file evidence is checked against the live original bytes before the buffer is released (`validate_local_evidence`); `CONTAINS` evidence must belong to an endpoint file; nullable node language with source is accepted. Bundle capabilities are derived from the adapters that actually ran (with per-file overrides and grammar versions), and the snapshot manifest now includes per-file parser/adapter selections, primary-parser availability, full query hashes (including the new site queries), expanded truncation codes, and reported diagnostics — so a zero diagnostic budget still yields a `DIAGNOSTICS_SUPPRESSED` marker in the bundle.

### M4 extraction (`sites.py`, `sites_python.py`, `sites_tree.py`, `queries/{ecma,java}_sites.scm`)

Typed facts only — no edges, no resolution, no framework logic:

- **Python (AST):** `IMPORT_SITE` for `import`/`from` (module, relative level, names, aliases; conflicting duplicate aliases split into per-alias occurrences), `CALL_SITE` for direct/member/expression calls with receiver/member split, ordered positional/keyword/`*`/`**` arguments (arity `null` when spread), `DECORATOR` facts owned by the decorated declaration (application calls owned by the enclosing scope), and `LITERAL` facts promoted from call/annotation arguments.
- **ECMA (JS/JSX/TS/TSX, one tree walk driven by `ecma_sites.scm` captures):** static imports (default/named/namespace/side-effect), re-exports, `import X = require(...)`, literal `require`/dynamic `import()` as both `CALL_SITE` and `IMPORT_SITE` with binding aliases where statically present, direct/member/new/constructor calls, tagged templates excluded, `@decorator` facts (including parameter decorators owned by the parameter).
- **Java (`java_sites.scm`):** explicit/wildcard/static imports, direct/member/constructor/`this`/`super` invocations, and `ANNOTATION` facts on types, methods, fields and parameters.

Module specifiers are copied only when they match a safe spelling pattern; otherwise `module` is empty with `moduleOmitted` evidence (exact bytes remain in the source span). String literals are always redacted (`value: null`); only booleans, `null` and small integers carry values. Callee/receiver/member strings are identifier-chain projections only (`<expression>` otherwise) — no arbitrary receiver serialization. Sites inside unrepresented scopes are omitted. Per-file site budget is 16,384; exceeding it (or a query failure) drops that file's sites, emits a diagnostic, and downgrades its `imports`/`callSites` capabilities to `unsupported`. Recovered/partial files emit no sites. Capabilities: `imports`/`callSites` = `partial` for Python/JavaScript/TypeScript/Java on clean parses; `callResolution`/`controlFlow`/`dataFlow` remain `unsupported` everywhere.

### Labeled results

Hand-labeled M4 fixture (`backend/tests/fixtures/analyzer/sites/`, 6 files; expectations written in `test_sites.py` from the sources, not generated): **57/57 sites matched — precision 1.000, recall 1.000** (22 `CALL_SITE`, 16 `IMPORT_SITE`, 13 `LITERAL`, 3 `DECORATOR`, 3 `ANNOTATION`), including two distinct same-line `run(value)` calls, overload-correct annotation ownership, and no leakage of the fixture's redacted string values into serialized output. Dogfooding this repository: 77 files → 3,907 nodes, 3,830 `CONTAINS` edges, 5,468 facts (3,538 calls, 342 imports, 1,497 literals, 88 decorators, 3 annotations), 73 parsed / 2 partial / 2 unsupported, no site failures. Isolated-subprocess tests verify one read per target file, no writes, and no execution of target code.

| Files | Responsibility |
|---|---|
| `backend/app/analysis/{sites,sites_python,sites_tree}.py`, `queries/{ecma,java}_sites.scm`, `queries/python_definitions.scm` | M4 facts and recovery query |
| `backend/tests/analyzer/{test_sites,test_stabilization}.py`, `fixtures/analyzer/sites/*` (6 files) | Hand-labeled M4 expectations and M3.1 regressions |
| Modified: `adapters.py`, `pipeline.py`, `query.py`, `validation.py`, `definitions.py`, `extract_{python,ecma,java}.py`, `symbols.py`, `test_contracts.py`, `test_definitions.py`, `test_pipeline.py`, this log, `docs/ANALYZER_INTEGRATION.md` | Stabilization, capabilities, fingerprint |

### Verification

| Exact command (from `backend/`) | Result |
|---|---|
| `../../.venv/bin/python -B -m pytest -q tests/analyzer` | **251 passed, 0 failed, 0 skipped** (237 baseline + 6 site + 6 stabilization + 2 validator from M3) |
| `../../.venv/bin/python -B -m pytest --collect-only -q tests/analyzer` | 251 collected |
| `../../.venv/bin/python -B -m app.analysis.export_schema --check` | Exit 0, no drift |

**Limits:** no resolution, no `CALLS`/`IMPORTS` edges, no control/data flow; dynamic/non-literal `require`/`import()` and computed callees are recorded only as opaque `<expression>` sites where representable; destructured bindings beyond simple patterns, TS `import equals` with non-require targets, and Java enhanced-for variables remain uncovered. At the time of M4, the production `pathspec`/packaging gap was unchanged (fixed in M5.1). **Proposed M5, not implemented:** resolve M4 sites against `SymbolIndex` plus Yana-supplied, fingerprinted manifest hints (see `docs/ANALYZER_INTEGRATION.md`); no graph construction. Stopped after M4.

## M5 — conservative cross-file resolution

**Engineering gate passed.** Baseline: 251 tests passed. Resolution runs only after the complete local inventory is extracted and indexed, over normalized records — no source is reread, no target code is executed, and no second scanner/parser/index/wire model was created. No shared contract, dependency, teammate package, legacy service, route, persistence, graph algorithm, framework detector, frontend or tutor code was changed; nothing was committed or pushed. Stopped after M5; M6 is not implemented.

| Files added | Responsibility |
|---|---|
| `backend/app/analysis/{hints,relationships,resolve_imports,resolve_calls,resolution}.py` | Typed caller hints; status-preserving aggregation/placeholders; per-language import binding; lexical/inheritance/overload resolution; post-index stage |
| `backend/tests/analyzer/test_resolution.py`, `fixtures/analyzer/resolution/*` (15 files) | Independently hand-labeled multifile chains, negatives, hint validation, evidence and live-handoff tests |
| `docs/examples/m5-analysis-bundle.json` | Real regenerated `AnalysisBundle` for the resolution fixture (sanitized: no absolute root, no redacted string values) |

Modified: `options.py` (`resolve_relationships`, `resolution_hints` — fingerprinted via the snapshot options manifest), `pipeline.py` (analyzer `m5-1`, resolution version in snapshot, `callResolution=partial` wiring), `validation.py` (unrelated-evidence rejection, below), `sites*.py` (Java argument literal types; binding-uncertainty markers), `extract_{python,ecma,java}.py` (Python `instanceReceiver`, ECMA `exportNames`/CommonJS-default markers, inheritance base ranges, Java interface `extends`).

### Preflight findings (fixed before resolver work, with regressions)

- **Framework literals:** decorator/annotation string arguments are *not* values in the bundle — M4 redacts every string literal (`value: null`) while preserving the exact byte span. Verified by test: consumers holding authorized source recover the route string (`"/fake/:id"`) by span only; the serialized bundle contains no plaintext. No redaction change was made.
- **Semantic validation gap:** `validate_artifact` previously accepted unrelated extra evidence on a `CALLS` edge. M5 restricted evidence to a cited site, the target declaration, or a cited candidate; **M5.1 tightened this further** so cited candidates can no longer widen evidence (see F-01 below). Inheritance evidence must still be at a recorded base range or the declaration itself. `test_cross_file_evidence` in `test_resolution.py` and `test_contracts.py` regressions cover this.

### Resolution behavior

- **Aggregation:** edges keyed by `(sourceId, targetId, type, status)` via M0 `edge_id`; every distinct site ID and cited range is retained; an inferred site is never upgraded to `resolved` (the same pair may legitimately appear once as `resolved` and once as `inferred`). Unresolved targets are explicit `EXTERNAL_SYMBOL` placeholders (`unknown`); `knownExternal` is emitted only with positive hint evidence. Ambiguous candidates are preserved in `attrs.candidateIds`; recursion is a normal self-edge.
- **Python:** absolute imports resolve only through supplied `python_roots` (default: repository root, no namespace) — never by guessing a source root; relative imports resolve within the walked package without crossing a supplied root; `from pkg import name` accepts a declared member or a child module; aliases, `import a.b as c`, and package `__init__` re-exports from members are handled. Wildcard imports poison a scope conservatively. Conditional imports and not-yet-established bindings do not resolve.
- **ECMA:** relative specifiers use extension/index conventions (including `.js`→`.ts/.tsx` etc. for TypeScript); bare specifiers resolve only via hinted `path_mappings`; named/default/namespace imports, type-only imports (never runtime calls), re-export chains (cycle/depth/budget-bounded, diamonds counted once per path set) and literal `require` destructuring are handled. CommonJS is limited to guarded top-level `exports.x = f` / `module.exports = f` patterns (any other reference to `exports`/`module` invalidates the pattern); a shadowed `require` never binds. A direct `require` of a `module.exports = f` file is callable.
- **Java:** explicit/static/wildcard imports, same-package types, and single on-demand namespaces; multiple on-demand namespaces abstain. Visibility is proved (public, same-package, or enclosing-type access for `private`) before binding. Overloads resolve only on exact parameter-type evidence (primitives, literal types, or declared variable types; `String` intrinsic only when unshadowed and not imported) — arity alone never disambiguates, and `null` against two reference overloads abstains with both candidates. Constructors resolve to declared constructors or the implicit no-arg constructor of a plain class. `super(...)`/`super.m()` dispatch to the single resolved base; ordinary instance methods are `inferred` (possible override), `final`/`private`/`super` are `resolved`.
- **Cross-language guards:** no binding by globally unique simple name (a lone `lonely()` defined in an ambiguous shared module stays unresolved); shadowing by parameters, later declarations, block scope, rebindings, `global`/`nonlocal`, walrus/`del`/match bindings (recorded as binding-uncertainty, never as targets); computed callees/receivers stay unresolved with the original site preserved.
- **Capabilities:** `callResolution` is `partial` ("static lexical and explicit import bindings only") for cleanly parsed Python/JavaScript/TypeScript/Java files, `unsupported` otherwise; `controlFlow`/`dataFlow` remain `unsupported` everywhere. Truncation and suppressed diagnostics remain inventoried as before.

### Independently labeled accuracy (fixture-level site labels)

Labels in `test_resolution.py` were written from the fixture sources by hand; matching is on owner + path + exact source text + kind + status + target file/name (+ Java signature). Denominators are separate; inferred-correct is counted apart from resolved-correct.

> **Superseded by M5.1.** The table below is the M5 result. M5.1 adds source-backed Python re-exports, so the two former misses now resolve; the current table is in the M5.1 section.

| Kind | Gold sites | Resolvable gold | Predicted resolved | Correct resolved | Inferred (correct target) | Unresolved edges | Resolved precision | Recall vs resolvable | All-site coverage | Resolved false positives |
|---|---|---|---|---|---|---|---|---|---|---|
| `IMPORTS` | 17 | 15 | 14 | 14 | 0 | 3 | 14/14 = 1.000 | 14/15 = 0.933 | 17/17 | 0 |
| `CALLS` | 35 | 24 | 23 | 23 | 3 | 9 | 23/23 = 1.000 | 23/24 = 0.958 | 35/35 | 0 |
| `EXTENDS` | 3 | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 3/3 | 0 |
| `IMPLEMENTS` | 2 | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 2/2 | 0 |

The M5 recall misses were one deliberate gap: Python re-exports through `pkg/api.py` (`from .api import exported`, then `exported()`) abstained instead of chasing the intermediate import. M5.1 closes that gap with exact intermediate-site evidence; see below. Other verified chains include Python relative import → alias → cross-file call and `self.`-receiver inference; TS `@lib` path mapping → bridge re-export → `emit`; CJS destructured `require` → `fire`; Java static import, `Tools.emit("fixture")` → `emit(String)`, `new Tools(2)` → `Tools(int)`, and `super(1)` → `Tools(int)`. Negative cases verified: ambiguous `shared.twin` (both candidates retained, roots `r1`/`r2`), globally-unique-but-unimported `lonely()`, `Tools.choose(null)`, parameter-shadowed `run()`, type-only `Shape()` called as a value, and `callbacks[0]()`.

### This repository (dogfood, no hints)

The earlier M5 note measured `analyze_repository(Path('.'))` from `backend/`; that was the wrong working directory. The exact gate runs from the **repository root**. Post-M5.1, from the repository root: **117 files** (109 parsed, 6 partial, 2 unsupported) → 8,055 nodes, 7,191 facts, 8,978 edges; all 5,171 `CALL_SITE`/`IMPORT_SITE` facts are cited by at least one aggregated edge. The dogfood counts include the M5.1 test files added during this milestone, so they are not directly comparable to the pre-M5.1 numbers. See the M5.1 section for the separate backend-only measurement and the site-vs-edge breakdown.

### Runtime dependencies — pinned in M5.1

`backend/requirements.txt` now pins the runtime analyzer stack tested with CPython 3.12.10 (pydantic 2.14.4; pathspec 1.1.1; tree-sitter 0.27.0; python 0.25.0; javascript 0.25.0; typescript 0.23.2; java 0.23.5), matching `requirements-dev.txt`. `pathspec` is imported unconditionally by `options.py` and `scanner.py`; omitting it was a pre-existing deployment blocker. Other application dependencies keep their prior ranges. The hosting config (Dockerfile/`render.yaml`) is still not in this repo, so deployment files cannot be changed here.

`app/analysis/queries/*.scm` are loaded through `importlib.resources`; there is no `pyproject.toml`/`setup.py` in this checkout, so no packaging metadata change is possible. Deployments must ship the `queries/` directory beside `app/analysis`. A clean-venv smoke procedure is prepared at `backend/tests/analyzer/clean_venv_smoke.sh` but **was not run**: installing/upgrading dependencies requires explicit approval. No packages were installed or upgraded in M5.1.

### Verification

| Exact command (from `backend/`) | Result |
|---|---|
| `../../.venv/bin/python -B -m pytest -q tests/analyzer` | **265 passed, 0 failed, 0 skipped** (251 baseline + 14 M5) |
| `../../.venv/bin/python -B -m pytest --collect-only -q tests/analyzer` | 265 collected |
| `../../.venv/bin/python -B -m app.analysis.export_schema --check` | Exit 0, no drift |
| `PYTHONPATH=. ../../.venv/bin/python -B tests/analyzer/test_resolution.py --write-handoff` | Regenerates `docs/examples/m5-analysis-bundle.json`; prints the accuracy table above |

`test_handoff_is_live_and_relocatable` re-analyzes a copied checkout, proves byte-identical canonical JSON, target immutability, JSON-Schema validation, and that the committed handoff bundle validates against original fixture bytes. **Limits:** no `package.json` `exports` maps or `node_modules` resolution (relative specifiers and hinted mappings only); Java overloads need exact type evidence (no widening/subtyping/generics); method inheritance follows a single unambiguous base; decorated/virtual dispatch is at best `inferred`. M5 stopped here; M5.1 follows.

## M5.1 — semantic-integrity and deployment fixes

**Scope.** Authorized M5.1 only. No M6, no resolver redesign, no shared-contract/schema change, no commit/push/merge. Baseline: 251 tests (end of M4) and 265 tests (end of M5); current suite **286 passed, 0 failed, 0 skipped**.

### F-01 — evidence admissibility and candidate non-widening

Before M5.1, `validate_artifact` accepted any extra evidence range on a source relationship and allowed cited *candidate* declarations to widen admissible evidence. Reproduction: add an unrelated range (or a candidate node's range) to a `CALLS` edge; validation passed.

Now evidence is admissible only when it exactly equals one of:

- a cited site fact's `source` for the edge (owner must match; type must match `IMPORTS`/`CALLS`);
- the resolved target declaration's `source` for `IMPORTS`/`CALLS` (cross-file target evidence);
- for `EXTENDS`/`IMPLEMENTS`, the owner declaration, a recorded `baseRanges`/`interfaceRanges` reference, or the target declaration;
- for other edges, the source of one of the two endpoint nodes;
- an explicitly listed `attrs.extensions.supportingSiteIds` site fact (used by re-export chains), whose source must already be in `evidence`.

Candidates are still validated for existence but **cannot widen evidence**. `CONTAINS` no longer accepts evidence from an unrelated file merely because both endpoints share that file; only endpoint sources are admissible. Exact range/line equality is compared through the serialized `SourceReference`; when the consumer passes original bytes, `validate_artifact(artifact, sources)` additionally verifies fingerprints and byte/line agreement. Producer extraction still validates every span against original bytes before releasing the buffer.

Tests: `test_candidate_sources_never_widen_relationship_evidence`, `test_exact_evidence_range_is_required_for_a_site`, `test_cross_file_evidence_is_rejected`, and round-trip tamper tests in `test_contracts.py`.

### F-02 — canonical identities and status invariants

Serialized-artifact validation now recomputes, from inputs present in the artifact:

- every edge ID: `edge_id(sourceId, targetId, type, status)`;
- every `FILE` node ID: `file_id(source.file)`;
- every `CALL_SITE`/`IMPORT_SITE`/fact ID: `fact_id(ownerId, kind, source)`; repeated `(owner, kind, source)` groups are rejected because the producer assigns occurrence 0 and enforces unique record IDs.

Status checks now block a promotion that only recomputes the edge ID: `inferred`/`unresolved` require a reason, `resolved` cannot carry an inference reason unless it is a hinted external binding, unresolved edges require an `unknown` placeholder, and unknown placeholders cannot be resolved/inferred targets.

**Documented limits.** Entity IDs need producer-only inputs: lexical components and signature tokens are not serialized in node records, so they cannot be recomputed from a bundle alone. `source_snapshot_id` needs the full options manifest plus grammar/query/extractor version map, which is not serialized; `GraphSnapshot`'s own fingerprint is recomputed and checked, but its `sourceSnapshotId` is treated as producer provenance. Clearing an inference reason and recomputing an ID can still forge a `resolved` edge; full authenticity needs producer context/signature. Consumers must not infer entity/source-snapshot IDs from names or paths.

Tests: arbitrary edge/file/fact IDs, status mutation/promotion, invalid graph snapshot ID, and an A-B-A status/reason sequence in `test_contracts.py`.

### F-03 — runtime pins and query resources

- `backend/requirements.txt`: pydantic, pathspec, tree-sitter, and all four grammar packages pinned to the versions above; `pathspec` added.
- Resource completeness test asserts every declared `.scm` file exists, is non-empty, and nothing undeclared is shipped.
- Existing tests prove cwd-independent `importlib.resources` loading and that a missing mandatory site query emits `QUERY_RESOURCE` and downgrades affected `imports`/`callSites` capabilities to `unsupported` instead of silently returning sites.
- Clean-venv procedure prepared but not executed (approval pending).

### F-06 — conditional Python definitions

Python extraction now marks any `FUNCTION`/`METHOD`/`CLASS` declared inside `if`/`try`/`except`/`for`/`async for`/`while`/`match` with `attrs.extensions.conditionalDeclaration`. Resolution reuses the existing `bindingUncertain` channel: a unique conditional declaration is `inferred` with reason `"Declaration is only conditionally established."`; competing conditional definitions (or a conditional binding that is not unique) stay `unresolved`; unconditional definitions remain `resolved`; shadowing/rebinding remains unresolved. No CFG or M6 analysis was added.

Tests cover unconditional, conditional (`if`, `for`, `while`, `try`), competing definitions, and shadowing in `test_resolution.py`.

### Python re-exports — bounded, source-backed

`Imports.python_exported`/`python_member` follow simple module-level Python re-exports through `__init__.py` and intermediate modules, including aliases, using only already-extracted `IMPORT_SITE` facts. Each indirect binding records the exact intermediate site IDs in `supportingSiteIds`; their source ranges are added to the edge evidence and validated as above. Conditional imports, wildcard imports, cycles, depth > 16, more than 32 candidate IDs, and ambiguous/rebound names preserve uncertainty (`unresolved` with reason or retained candidates). No code is executed, no star-export set is computed, and no arbitrary receiver inference was added.

The labeled fixture now resolves **15/15 resolvable imports** and **24/24 resolvable calls**, with 3 inferred calls counted separately and zero resolved false positives. Re-export tests also cover direct/intermediate/alias chains, conditional/wildcard/cycle rejection, and source-backed support IDs. Edge/site multiplicity: one import fact can fan out to multiple edges (up to 14 in dogfood); call sites and call edges are not one-to-one.

### Accuracy and coverage after M5.1

Labeled fixture (site labels; inferred separate from resolved):

| Kind | Gold sites | Resolvable gold | Predicted resolved | Correct resolved | Inferred (correct target) | Unresolved edges | Resolved precision | Recall vs resolvable | All-site coverage | Resolved false positives |
|---|---|---|---|---|---|---|---|---|---|---|
| `IMPORTS` | 17 | 15 | 15 | 15 | 0 | 2 | 15/15 = 1.000 | 15/15 = 1.000 | 17/17 | 0 |
| `CALLS` | 35 | 24 | 24 | 24 | 3 | 8 | 24/24 = 1.000 | 24/24 = 1.000 | 35/35 | 0 |
| `EXTENDS` | 3 | 3 | 3 | 3 | 0 | 0 | 1.000 | 1.000 | 3/3 | 0 |
| `IMPLEMENTS` | 2 | 2 | 2 | 2 | 0 | 0 | 1.000 | 1.000 | 2/2 | 0 |

These are fixture-level site labels, not general language accuracy. `all-site coverage` means the site has a labeled expected target; it is not runtime dispatcher coverage. `resolved` means static source/import evidence, not guaranteed runtime dispatch.

Dogfood, no hints, post-M5.1 (same pinned environment). **Repository root** (the correct gate cwd) vs **`backend/` only**:

| Scope | Files | Nodes | Facts | Edges | Call sites | Calls edges | Import sites | Import edges |
|---|---|---|---|---|---|---|---|---|
| repository root | 117 | 8,055 | 7,191 | 8,978 | 4,714 | 3,122 | 457 | 811 |
| `backend/` only | 112 | 7,333 | 6,992 | 8,567 | 4,592 | 3,059 | 424 | 676 |

Backend-only site-level status is also separate from its edge status: 1,153 call sites resolved-only / 327 inferred-only / 3,112 unresolved-only; 168 import sites resolved-only / 255 unresolved-only / 1 mixed. Repository-root fact kinds: 4,714 calls, 457 imports, 1,916 literals, 101 decorators, 3 annotations. Edge status counts (aggregated edges, not sites): `CALLS` 554 resolved / 223 inferred / 2,345 unresolved; `IMPORTS` 218 resolved / 593 unresolved; `EXTENDS` 43/38; `IMPLEMENTS` 2/2; `CONTAINS` 4,960 resolved. All 5,171 call/import sites are cited by at least one edge. Site-level status is not the same as edge status: call sites split 928 resolved-only / 320 inferred-only / 3,466 unresolved-only; import sites split 110 resolved-only / 346 unresolved-only / 1 mixed resolved+unresolved. There are 125 import facts with multiple names, each fanning out to multiple edges (maximum 14 edges per fact); call edges aggregate 1–29 sites. Ambiguity/externality is reported separately from status: repository root has 225 edges carrying 226 candidate IDs and `backend/`-only has 232 edges carrying 233 (candidates are retained, never merged); neither run has a `knownExternal` edge because no positive dependency hints were supplied. Every `inferred`/`unresolved` edge carries a reason and no non-external `resolved` edge does. The earlier "4,503 call sites ↔ 2,993 call edges" phrasing conflated sites with aggregated edges; the numbers above keep them separate and include M5.1 test files in the analyzed tree.

### Verification

| Exact command | Result |
|---|---|
| `PYTHONPATH=backend ../.venv/bin/python -B -m pytest -q backend/tests/analyzer` (repository root) | **286 passed, 0 failed, 0 skipped** |
| `PYTHONPATH=backend ../.venv/bin/python -B -m pytest --collect-only -q backend/tests/analyzer` | 286 collected |
| `cd backend && ../../.venv/bin/python -B -m app.analysis.export_schema --check` | Exit 0, no schema drift |
| `PYTHONPATH=backend ../.venv/bin/python -B backend/tests/analyzer/test_resolution.py --write-handoff` | Regenerates the handoff and prints the accuracy table |
| `cd backend && PYTHONPATH=. ../../.venv/bin/python -B tests/analyzer/benchmark_scaling.py --files 100 --files 1000 --repeats 2` | 100 files: 0.208 s median; 1,000 files: 2.939 s median (single machine, two repeats; scaling remains near-linear) |
| `cd backend && sh tests/analyzer/clean_venv_smoke.sh` | **Not run** — dependency installation needs explicit approval |

The handoff (`docs/examples/m5-analysis-bundle.json`) is regenerated through that explicit command: 15 files, 84 nodes, 56 facts, 113 edges (22 resolved / 3 inferred / 8 unresolved `CALLS`; 15 resolved / 2 unresolved `IMPORTS`), 2 edges with `supportingSiteIds`, snapshot `source:91bd2762…`, 126,235 bytes, no absolute paths, no plaintext string literals. It validates against the published schema and original fixture bytes. Two consecutive analyses produce identical canonical JSON and snapshot ID; a copied checkout is analyzed without modifying target bytes. All ordinary tests are read-only with respect to the repository.

**Files added/changed for M5.1** (staging list; nothing staged): `backend/app/analysis/{validation,relationships,resolution,resolve_imports,resolve_calls,extract_python,pipeline}.py`, `backend/requirements.txt`, `backend/tests/analyzer/{test_contracts,test_resolution,test_queries}.py`, `backend/tests/analyzer/{benchmark_scaling.py,clean_venv_smoke.sh}`, `docs/ANALYZER_PROGRESS.md`, `docs/ANALYZER_INTEGRATION.md`, `docs/examples/m5-analysis-bundle.json`.

**Remaining blockers/limits.** Clean-venv installation/audit is pending approval; the hosting config is outside this repo; entity/source-snapshot authenticity still requires producer context; Python re-exports intentionally abstain on conditional/wildcard/dynamic/cyclic/over-budget cases; no M6, no commit/push/merge. **M5.1 assessment: implemented and verified within the authorized scope.**
