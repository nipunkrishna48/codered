# Analyzer progress

## M0 — contracts and environment

**Engineering gate passed; human contract review pending.** Baseline: `main` at `c1adb10`. No production call sites changed. The v2 models can be imported without `app.config`, FastAPI, SQLite, NetworkX or filesystem writes. M1 has not started.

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
