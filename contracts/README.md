# Source contracts v2.0 — proposed for team review

`AnalysisBundle` is Saksham's normalized **source** output. Yana supplies the approved root and configuration hints and owns framework/configuration enrichment and service links. Nipun owns `GraphSnapshot`, graph construction, CFGs and lineage. The SLM/frontend developer is a downstream consumer. These schemas do not replace the existing HTTP DTOs or persisted project views.

`sample-bundle.json` and `sample-graph.json` are **hand-labeled mocks**, not analyzer output. `MOCK_FIXTURE` marks them even when detached from this README. Both refer to original bytes in `backend/tests/fixtures/analyzer/contract/`. The Python example has two calls to `double`, an unresolved import, a conditional early return and assignment/argument facts. Java has two overloads; JavaScript has an independent function. Only the enriched example adds two illustrative blocks and a successor edge. Neither sample claims complete extraction.

## Reading and validation

1. Select `analysis-bundle-schema.json` or `graph-schema.json` (JSON Schema Draft 2020-12). The shared model source is `backend/app/analysis/contracts.py`. The wire format uses camelCase keys and exact literal tags. Unknown fields and incompatible types are rejected by the producer models.
2. In Python, use `AnalysisBundle.model_validate_json(raw)` or `GraphSnapshot.model_validate_json(raw)`, **then** `validate_artifact(model, sources)`. The latter raises `ValueError` on broken links, duplicate IDs, invalid capability coverage, inconsistent source evidence or incorrect graph fingerprint. `sources` is a caller-supplied mapping of relative path to original bytes; the validator never opens paths from a payload. Omitting it checks inventory bounds, not exact byte/line correspondence or file hashes. JSON Schema alone cannot enforce these invariants.
3. Contract errors reject the artifact. Isolated future extraction errors belong in `diagnostics` alongside usable results. Messages are short, single-line descriptions with a stable `code` and `severity`; use counts instead of source dumps. A diagnostic for a skipped path may name a file absent from the inventory, but a `source` range always references an inventory file.

### Files and evidence

- Paths are nonempty, repository-relative POSIX paths. No drive/UNC paths, backslashes, empty segments, `.`/`..` or control characters. This is a wire convention, not filesystem authorization.
- Hash the exact bytes with SHA-256. M0 supports UTF-8; do not replacement-decode, strip a BOM or normalize CRLF before measuring. `lineCount` is LF count plus one for a nonempty unterminated last line. CR belongs to the current line. Empty file: zero physical lines.
- `startLine`/`endLine` are one-based inclusive. Optional `startByte`/`endByte` occur together and describe `[start,end)` on UTF-8 boundaries. A nonempty span ending at column zero includes the preceding line, not the following one. For a zero-width anchor use the line at the insertion point. EOF after a final LF is `lineCount+1`, EOF without LF is the last line, and empty-file EOF is line 1, `[0,0)`. Use explicit byte offsets for virtual EOF lines. Line-only evidence cannot distinguish two sites on the same line.
- `parseStatus`: `pending` = inventoried, not attempted; `parsed` = successful syntax parse; `partial` = recovered/incomplete; `failed` = attempted without usable syntax; `unsupported` = no available parser. Skipped non-source inputs can be diagnostic-only. These statuses do not imply semantic support.

### Entities, facts and relationships

Use the schema's `Node.type` vocabulary. Files/directories identify inventory structure; modules/packages identify language namespaces. Classes, types, procedures, functions, methods, variables, fields, parameters and constants are source entities. `qualifiedName` is for humans and lookup, **not** a unique key. A declaration has a source ref; structural nodes and placeholders may have null source/language. `EXTERNAL_SYMBOL` requires `attrs.placeholderKind`: `unknown` when no binding is known, `knownExternal` only with independent evidence. `BASIC_BLOCK` belongs to the graph.

Facts record what the source says whether resolution succeeds or not. `kind` selects the exact `attrs` schema: `IMPORT_SITE`, `CALL_SITE`, `ANNOTATION`/`DECORATOR`, `LITERAL`, `CONTROL_IR`, `DATA_ASSIGNMENT`, `DATA_ARGUMENT` or `DATA_RETURN`. Every fact has an existing owner; use a file or module for top-level expressions. Arguments keep syntactic order; `DATA_ARGUMENT.index` is zero-based and must identify the same expression/name on the referenced call. Expressions retain a source range even when text is omitted. Only bounded, safely decoded literals may have values; `redacted: true` requires `value: null`. No expression is evaluated.

Extension metadata belongs under `attrs.extensions` on typed payloads; instruction and diagnostic `attrs` are themselves JSON maps. Opaque metadata is limited to 8 KiB per map and finite JSON values. Consumers must not interpret extensions as overrides of standard fields. Bounds are not secret detection: the producer must omit sensitive literals/snippets before constructing any record.

| Edge | Direction |
|---|---|
| `CONTAINS` | Lexical/structural parent → child |
| `IMPORTS`, `DEPENDS_ON` | Importer → imported entity; dependent → dependency |
| `EXTENDS`, `IMPLEMENTS` | Child → parent; implementation → interface |
| `CALLS` | Caller → callee (self-recursion allowed) |
| `HANDLES`, `REQUESTS` | Endpoint → handler; calling component → endpoint |
| `FLOWS_TO`, `DATA_FLOWS_TO` | Block → successor; data origin → destination |
| `READS`, `WRITES` | Reader/writer → storage |
| `CONFIGURES`, `REFERENCES` | Configuration → configured entity; referrer → referenced entity |

`resolved` means supported by static evidence under the resolver's assumptions, not guaranteed runtime dispatch. `inferred` is a plausible binding with a reason. `unresolved` requires a reason and an actual `unknown` placeholder; a failed lookup does not establish an external dependency. Candidate IDs must identify nodes. Aggregate per `(sourceId,targetId,type,status)`; for `CALLS`/`IMPORTS` keep the owner-matched site IDs **and every distinct cited source range**. Two calls are two facts even when they share an edge. Facts need not have edges before the resolver runs.

### Control IR and capabilities

`CONTROL_IR.attrs.root` is a recursive instruction with an ID, lexical owner, source, kind and support status. `groups` is an **ordered list** of named instruction lists, not a flattened block or an unordered map. For example, the sample sequence contains `ASSIGN`, `IF` with a `then` group ending in `RETURN`, and a separate final `RETURN`. Conditions are source expressions; `callSiteIds` and `variableIds` link to facts and symbols. Unsupported syntax can use `UNKNOWN` with partial/unsupported status. Nothing here implies CFG reachability or exact runtime dispatch.

Every detected language declares `parsing`, `definitions`, `imports`, `callSites`, `callResolution`, `controlFlow`, `dataFlow`. A default record applies to the language; an optional file-specific record overrides that capability only. `supported` means tested for its stated constructs; `partial` and `unsupported` require a reason. Empty facts alone say nothing about support. All sample capabilities are `unsupported`: hand labels are not extraction tests.

### Identity, ordering and provenance

- `identity.py` hashes UTF-8 compact JSON arrays `[namespace, 1, ...parts]` with sorted object keys and SHA-256. Prefixes distinguish file, entity, site, fact, edge, source snapshot and graph snapshot. File IDs hash canonical paths, not content. The ID format is producer policy; consumers should treat record IDs as opaque.
- Entity keys include language, path, namespace components, kind, lexical path **including the name**, semantic signature tokens and occurrence. Supply grammar-derived signature components, not formatted declarations. Trivia never belongs in signature tokens; meaningful spaces inside tokens must survive. Use zero-based declaration order **within an otherwise identical key**, not a repository-wide counter. For anonymous definitions without a semantic discriminator, use a documented lexical occurrence/anchor. Whitespace can change evidence and site IDs without renaming named entities. Moves, renames, signature changes and reordering identical declarations can change entity IDs.
- `fact_id` uses owner, kind, source coordinates and occurrence; call and import facts use the `site:` prefix. `edge_id` uses direction, kind and status. Canonical output sorts files by path; records by ID; languages, candidate IDs, aggregated site IDs and tested constructs lexically; capabilities by language/file/name; evidence and diagnostics by their canonical JSON. Mapping keys are sorted. Ordered syntax, lexical/signature components, per-instruction lists and extension arrays keep producer order.
- `source_snapshot_id` hashes schema/analyzer version, sorted `(path,language,sha256)` inventory, versions and options. The producer must supply **all** influential inputs: grammar/query/extractor versions, module-root/configuration hints, selected capabilities, ignore/budget policies and any skipped-input state that changes the result. No absolute roots, timings or UUIDs. Consumers without that input manifest cannot recompute a source ID from the bundle alone.
- **Proposed provenance fields:** `GraphSnapshot.sourceSnapshotId` names the source bundle, `enrichmentVersion` identifies the enriching implementation, and `snapshotId` is a distinct `graph:` hash of both plus the canonical enriched payload (excluding the ID itself). Validate this hash, then compare `sourceSnapshotId` with the bundle you actually consumed. Source and enriched IDs are not interchangeable.

## Regenerate and check

From `codered/backend/` in this checkout (`../../.venv/bin/python`):

```sh
../../.venv/bin/python -m app.analysis.export_schema
../../.venv/bin/python -m app.analysis.export_schema --check
PYTHONPATH=. ../../.venv/bin/python tests/analyzer/test_samples.py --write-samples
../../.venv/bin/python -m pytest -q tests/analyzer
```

`--check` reports stale/missing schemas and exits nonzero without writing. Samples are rebuilt from the **manual labels** in `test_samples.py`; it reads the three fixtures as bytes, never as modules. Pin changes to the schema generator deserve a drift review even when wire semantics are unchanged.

**Pending human approval:** Nipun — graph/source provenance, edge aggregation/placeholder conventions and IR group/reference semantics. Yana — root and namespace hints in the fingerprint, skipped-file diagnostics, redaction and metadata needed for enrichment. Both — v2 field names, status vocabulary, capability overrides and compatibility policy. No consumer sign-off or application cutover is implied by these fixtures.
