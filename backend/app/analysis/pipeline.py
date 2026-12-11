"""Standalone parsing inventory; no schema changes, graph building or application state."""

from collections import Counter
from pathlib import Path

from .adapters import AdapterRegistry, LocalExtraction
from .contracts import Capability, Diagnostic, FileRecord, Record
from .options import AnalysisOptions
from .parsers import ParserInfo, ParserRegistry
from .query import DECLARATIONS, QueryEngine
from .scanner import ScannedFile, scan_repository
from .syntax import issue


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


def _parse_file(item: ScannedFile, parsers: ParserRegistry, adapters: AdapterRegistry,
                queries: QueryEngine) -> tuple[ParsedFileInventory, list[Diagnostic]]:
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
    try:
        local = adapter.extract(parsed, queries) if adapter else LocalExtraction()
        semantic = (adapter or adapters.fallback).capabilities(parsed)
    except Exception:
        diagnostics.append(issue(parsed.source, "ADAPTER_FAILURE", "Adapter failed; no local extraction retained."))
        local = LocalExtraction()
        semantic = adapters.fallback.capabilities(parsed)
    available = parsed.parser.availability == "available"
    # A malformed file doesn't make its grammar unavailable.
    if parsed.record.parseStatus == "partial":
        status, reason = "partial", "Recovered or incomplete syntax in this file."
    elif available:
        status, reason = "supported", None
    else:
        status, reason = "unsupported", "No usable registered grammar."
    parsing = Capability(language=parsed.record.language, file=parsed.record.path, name="parsing",
                         status=status, reason=reason, grammarVersion=parsed.parser.grammar_version)
    return ParsedFileInventory(record=parsed.record, parser=parsed.parser, backend_used=parsed.backend_used,
                               adapter=adapter.name if adapter else None, declaration_probe_matches=probe_count,
                               capabilities=[parsing, *semantic], local=local), diagnostics


def parse_repository(root: Path, options: AnalysisOptions = AnalysisOptions(), *,
                     parsers: ParserRegistry | None = None, adapters: AdapterRegistry | None = None,
                     queries: QueryEngine | None = None) -> ParsingInventory:
    parsers = parsers or ParserRegistry.core()
    adapters = adapters or AdapterRegistry()
    queries = queries or QueryEngine()
    files = []
    diagnostics = []
    counts: Counter[str] = Counter()
    with scan_repository(root, options) as scan:
        for item in scan.files:
            row, issues = _parse_file(item, parsers, adapters, queries)
            files.append(row)
            counts.update(d.code for d in issues)
            diagnostics.extend(issues[:options.max_diagnostics - len(diagnostics)])
        counts.update(scan.stats.diagnostic_counts)
        diagnostics.extend(scan.diagnostics[:options.max_diagnostics - len(diagnostics)])
    return ParsingInventory(files=files, diagnostics=diagnostics, diagnostic_counts=dict(sorted(counts.items())),
                            suppressed_diagnostics=counts.total() - len(diagnostics))
