"""One-scan parse inventory or validated source bundle, without graph enrichment."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from importlib.resources import files as resource_files
from pathlib import Path

from .adapters import AdapterRegistry, LocalExtraction
from .contracts import (
    AnalysisBundle, Capability, Diagnostic, FileRecord, Record,
)
from .definitions import file_node
from .options import AnalysisOptions
from .parsers import ParserInfo, ParserRegistry
from .query import DECLARATIONS, RECOVERED_DEFINITIONS, SITE_QUERIES, QueryEngine
from .relationships import ProducerDecisions
from .resolution import VERSION as RESOLUTION_VERSION, resolve
from .scanner import ScannedFile, scan_repository
from .symbols import SymbolIndex
from .syntax import issue
from .validation import validate_artifact, validate_local_evidence

ANALYZER_VERSION = "m5-1"
EXTRACTOR_VERSION = "m5-local-2"
_TRUNCATION_CODES = {"FILE_COUNT_LIMIT", "FILE_SIZE_LIMIT", "TOTAL_BYTES_LIMIT", "DEPTH_LIMIT",
                     "IGNORE_LIMIT", "ENTRY_LIMIT", "READ_LIMIT", "SITE_LIMIT"}


class ParsedFileInventory(Record):
    record: FileRecord
    parser: ParserInfo
    backend_used: str | None
    adapter: str | None
    declaration_probe_matches: int | None
    capabilities: list[Capability]
    local: LocalExtraction


class ParsingInventory(Record):
    files: list[ParsedFileInventory]
    diagnostics: list[Diagnostic]
    diagnostic_counts: dict[str, int]
    suppressed_diagnostics: int


@dataclass(frozen=True)
class AnalysisResult:
    bundle: AnalysisBundle
    index: SymbolIndex
    inventory: ParsingInventory
    decisions: ProducerDecisions | None = None


def _parse_file(item: ScannedFile, parsers: ParserRegistry, adapters: AdapterRegistry,
                 queries: QueryEngine, include_file: bool) -> tuple[ParsedFileInventory, list[Diagnostic]]:
    parsed = parsers.parse(item)
    diagnostics = list(parsed.diagnostics)
    probe_count = None
    resource = DECLARATIONS.get(parsed.parser.variant)
    if parsed.backend_used == "tree_sitter" and parsed.payload is not None and resource:
        probe = queries.run(parsed, resource)
        diagnostics.extend(probe.diagnostics)
        if not probe.diagnostics:
            probe_count = len(probe.matches)

    adapter = adapters.select(parsed)
    adapter_name = adapter.name if adapter else None
    try:
        local = adapter.extract(parsed, queries) if adapter else LocalExtraction()
        semantic = (adapter or adapters.fallback).capabilities(parsed)
        validate_local_evidence(local, parsed.source)
        if local.diagnostics:
            diagnostics.extend(local.diagnostics)
            for cap in semantic:
                if cap.name in {"imports", "callSites"}:
                    cap.status = "unsupported"
                    cap.reason = "Site extraction incomplete; see diagnostics."
                    cap.testedConstructs = []
    except Exception:
        diagnostics.append(issue(parsed.source, "ADAPTER_FAILURE", "Adapter failed; no local extraction retained."))
        local = LocalExtraction()
        semantic = adapters.fallback.capabilities(parsed)
        adapter_name = adapters.fallback.name if adapter else None
    if include_file:
        local.nodes.insert(0, file_node(parsed.source, parsed.record.language))
    validate_local_evidence(diagnostics, parsed.source)
    available = parsed.parser.availability == "available"
    if parsed.record.parseStatus == "partial":
        status, reason = "partial", "Recovered or incomplete syntax in this file."
    elif parsed.record.parseStatus == "failed":
        status, reason = "unsupported", "Parser produced no syntax for this file."
    elif available:
        status, reason = "supported", None
    else:
        status, reason = "unsupported", "No usable registered grammar."
    parsing = Capability(language=parsed.record.language, file=parsed.record.path, name="parsing",
                         status=status, reason=reason, grammarVersion=parsed.parser.grammar_version)
    return ParsedFileInventory(record=parsed.record, parser=parsed.parser, backend_used=parsed.backend_used,
                               adapter=adapter_name, declaration_probe_matches=probe_count,
                               capabilities=[parsing, *semantic], local=local), diagnostics


def parse_repository(root: Path, options: AnalysisOptions = AnalysisOptions(), *,
                     parsers: ParserRegistry | None = None, adapters: AdapterRegistry | None = None,
                     queries: QueryEngine | None = None) -> ParsingInventory:
    """Historical M2 entry point: parse-only unless the caller supplies adapters."""
    return _inventory(root, options, parsers or ParserRegistry.core(), adapters or AdapterRegistry(),
                      queries or QueryEngine(), include_file=False)


def _inventory(root, options, parsers, adapters, queries, *, include_file,
               supplemental_types=None, on_supplemental=None):
    files = []
    diagnostics = []
    counts: Counter[str] = Counter()
    with scan_repository(root, options, supplemental_types=supplemental_types) as scan:
        for item in scan.files:
            if item.detection.grammar_variant == "inventory_only":
                on_supplemental(item)
                continue
            row, issues = _parse_file(item, parsers, adapters, queries, include_file)
            files.append(row)
            counts.update(d.code for d in issues)
            diagnostics.extend(issues[:options.max_diagnostics - len(diagnostics)])
        counts.update(scan.stats.diagnostic_counts)
        diagnostics.extend(scan.diagnostics[:options.max_diagnostics - len(diagnostics)])
    return ParsingInventory(files=files, diagnostics=diagnostics, diagnostic_counts=dict(sorted(counts.items())),
                            suppressed_diagnostics=counts.total() - len(diagnostics))


def _bundle_capabilities(inventory: ParsingInventory) -> list[Capability]:
    # Derive coverage from adapters that actually ran (including failures and
    # custom registries), preserving grammar/construct differences as overrides.
    groups = {}
    for row in sorted(inventory.files, key=lambda row: row.record.parseStatus != "parsed"):
        for cap in row.capabilities:
            groups.setdefault((cap.language, cap.name), []).append(cap)
    records = []
    rank = {"unsupported": 0, "partial": 1, "supported": 2}
    for caps in groups.values():
        best = max(caps, key=lambda cap: rank[cap.status])
        default = best.model_copy(update={"file": None})
        records.append(default)
        for cap in caps:
            if cap.model_copy(update={"file": None}) != default:
                records.append(cap)
    return sorted(records, key=lambda cap: (cap.language, cap.file or "", cap.name))


def _snapshot_versions(inventory: ParsingInventory) -> dict[str, str]:
    versions: dict[str, str] = {}
    seen = {}
    for row in inventory.files:
        info = row.parser
        seen[(info.variant, info.backend)] = info
    for (variant, backend), info in sorted(seen.items(), key=lambda item: (item[0][0], item[0][1] or "")):
        versions[f"parser:{variant}:{backend}"] = (
            f"{info.availability}|{info.backend_version}|{info.grammar_version}|abi={info.abi}")
    resources = [*DECLARATIONS.values(), RECOVERED_DEFINITIONS, *SITE_QUERIES.values()]
    for filename in sorted({resource.filename for resource in resources}):
        try:
            content = resource_files("app.analysis").joinpath("queries", filename).read_bytes()
            versions[f"query:{filename}"] = sha256(content).hexdigest()
        except OSError:
            versions[f"query:{filename}"] = "missing"
    for name in sorted({row.adapter or "none" for row in inventory.files}):
        versions[f"adapter:{name}"] = EXTRACTOR_VERSION if name != "parse_only" else "m2-parse-only"
    return versions


def analyze_repository_indexed(root: Path, options: AnalysisOptions = AnalysisOptions(), *,
                               parsers: ParserRegistry | None = None, adapters: AdapterRegistry | None = None,
                               queries: QueryEngine | None = None,
                               supplemental_types: Mapping[str, str] | None = None,
                               on_supplemental: Callable[[ScannedFile], None] | None = None) -> AnalysisResult:
    """Scan once, parse and extract per file, then assemble a validated bundle + index."""
    from .identity import source_snapshot_id

    parsers = parsers or ParserRegistry.core()
    adapters = adapters or AdapterRegistry.core()
    if supplemental_types and on_supplemental is None:
        raise ValueError("supplemental inventory requires a consumer")
    inventory = _inventory(root, options, parsers, adapters, queries or QueryEngine(), include_file=True,
                           supplemental_types=supplemental_types, on_supplemental=on_supplemental)
    nodes, edges, facts = [], [], []
    for row in inventory.files:
        nodes.extend(row.local.nodes)
        edges.extend(row.local.edges)
        facts.extend(row.local.facts)
    files = [row.record for row in inventory.files]
    manifest = options.model_dump(mode="json") | {
        "diagnosticCounts": dict(inventory.diagnostic_counts),
        "suppressedDiagnostics": inventory.suppressed_diagnostics,
        "truncated": bool(_TRUNCATION_CODES & set(inventory.diagnostic_counts)),
        "selections": [[row.record.path, row.record.parseStatus, row.parser.variant, row.backend_used,
                        row.adapter, adapters.version(row.parser.variant, row.backend_used)]
                       for row in inventory.files],
    }
    diagnostics = sorted(inventory.diagnostics, key=lambda d: d.model_dump_json())
    if supplemental_types:
        manifest["supplementalInventoryTypes"] = dict(supplemental_types)
    if inventory.suppressed_diagnostics:
        diagnostics.append(Diagnostic(code="DIAGNOSTICS_SUPPRESSED", severity="warning",
                                      message="Additional diagnostics omitted from the bounded inventory.",
                                      attrs={"count": inventory.suppressed_diagnostics,
                                             "diagnosticCounts": inventory.diagnostic_counts,
                                             "truncated": manifest["truncated"]}))
    if not any(file.parseStatus in {"parsed", "partial"} for file in files):
        # Request processing can succeed while source analysis has no usable
        # input. Unsupported-language files may still be inventoried records.
        diagnostics.append(Diagnostic(
            code="NO_SUPPORTED_SOURCES", severity="warning",
            message="No semantically analyzable source file was inventoried; only unsupported or supplemental files may exist.",
        ))
    manifest["reportedDiagnostics"] = [d.model_dump(mode="json") for d in diagnostics]
    versions = _snapshot_versions(inventory)
    versions["resolution"] = RESOLUTION_VERSION
    for variant in sorted({row.parser.variant for row in inventory.files}):
        primary = parsers.availability(variant)
        if primary is not None:
            versions[f"primary:{variant}"] = primary.model_dump_json()
    snapshot = source_snapshot_id(files, ANALYZER_VERSION, versions=versions, options=manifest)
    if options.resolve_relationships:
        for row in inventory.files:
            caps = {cap.name: cap for cap in row.capabilities}
            if row.record.language in {"Python", "Java", "JavaScript", "TypeScript"} and caps["callSites"].status != "unsupported":
                cap = caps["callResolution"]
                cap.status = "partial"
                cap.reason = "Static lexical and explicit import bindings only; dynamic dispatch may be uncertain."
                cap.testedConstructs = ["explicit imports", "lexical calls"]
                cap.grammarVersion = row.parser.grammar_version
    bundle = AnalysisBundle(
        schemaVersion="2.0", analyzerVersion=ANALYZER_VERSION, snapshotId=snapshot,
        languages=sorted({f.language for f in files}), files=files, nodes=sorted(nodes, key=lambda n: n.id),
        edges=sorted(edges, key=lambda e: e.id), facts=sorted(facts, key=lambda f: f.id),
        capabilities=_bundle_capabilities(inventory), diagnostics=diagnostics,
    )
    validate_artifact(bundle)
    index = SymbolIndex(nodes, edges)
    decisions = None
    if options.resolve_relationships:
        decisions = resolve(bundle, index, options.resolution_hints)
        validate_artifact(bundle, decisions=decisions)
    return AnalysisResult(bundle=bundle, index=index, inventory=inventory, decisions=decisions)


def analyze_repository(root: Path, options: AnalysisOptions = AnalysisOptions()) -> AnalysisBundle:
    """Public source boundary. Use analyze_repository_indexed for the local lookup index."""
    return analyze_repository_indexed(root, options).bundle
