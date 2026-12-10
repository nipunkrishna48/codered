"""Semantic checks for parsed v2 records. No path from an artifact is opened."""

from collections.abc import Iterable, Iterator, Mapping
from typing import get_args

from .contracts import (
    AnalysisBundle, ArgumentFact, CallSite, CapabilityName, Edge, Expression,
    GraphSnapshot, ImportSite, Instruction, Node, Record, SourceFact, SourceReference,
)
from .identity import graph_snapshot_id
from .source import SourceBytes


def _unique(values: Iterable, what: str) -> set:
    seen = set()
    for value in values:
        if value in seen:
            raise ValueError(f"duplicate {what}")
        seen.add(value)
    return seen


def _nested(value: object) -> Iterator[Record]:
    """Visit typed contract fields only; opaque JSON extensions cannot create references."""
    if isinstance(value, Record):
        yield value
        for name in type(value).model_fields:
            yield from _nested(getattr(value, name))
    elif isinstance(value, list):
        for item in value:
            yield from _nested(item)


def _known(ids: list[str], index: dict, what: str) -> None:
    if _unique(ids, what) - index.keys():
        raise ValueError(f"unknown {what}")


def _validate_edge(edge: Edge, nodes: dict[str, Node], facts: dict[str, SourceFact]) -> None:
    if edge.sourceId not in nodes or edge.targetId not in nodes:
        raise ValueError("unknown relationship endpoint")
    if edge.type == "CONTAINS" and edge.sourceId == edge.targetId:
        raise ValueError("self-containment")
    target = nodes[edge.targetId]
    if edge.type == "FLOWS_TO" and (nodes[edge.sourceId].type != "BASIC_BLOCK" or target.type != "BASIC_BLOCK"):
        raise ValueError("FLOWS_TO requires basic block endpoints")
    if edge.status == "unresolved":
        if target.attrs.placeholderKind != "unknown" or edge.attrs.dependencyKind not in (None, "unknown"):
            raise ValueError("unresolved target must be an unknown placeholder")
    elif target.attrs.placeholderKind == "unknown":
        raise ValueError("unknown placeholder cannot be a resolved or inferred target")
    if edge.status in ("inferred", "unresolved") and not edge.attrs.resolutionReason:
        raise ValueError("inferred or unresolved relationship needs a reason")
    _known(edge.attrs.candidateIds, nodes, "candidate")
    _known(edge.attrs.siteIds, facts, "site")
    evidence = _unique((ref.model_dump_json() for ref in edge.evidence), "evidence")
    required_kind = {"IMPORTS": "IMPORT_SITE", "CALLS": "CALL_SITE"}.get(edge.type)
    if required_kind and not edge.attrs.siteIds:
        raise ValueError("source relationship missing site IDs")
    for site_id in edge.attrs.siteIds:
        site = facts[site_id]
        if not isinstance(site, (ImportSite, CallSite)) or (required_kind and site.kind != required_kind):
            raise ValueError("incorrect site kind")
        if site.ownerId != edge.sourceId or site.source.model_dump_json() not in evidence:
            raise ValueError("site owner or evidence mismatch")


def _validate_fact(fact: SourceFact, nodes: dict, facts: dict, all_ids: set) -> None:
    owner = nodes.get(fact.ownerId)
    if owner is None or owner.language not in (None, fact.language):
        raise ValueError("unknown or incompatible fact owner")
    if owner.source and owner.source.file != fact.source.file:
        raise ValueError("fact and owner belong to different files")
    for item in _nested(fact):
        if isinstance(item, SourceReference) and item.file != fact.source.file:
            raise ValueError("nested fact evidence belongs to another file")
        if isinstance(item, Expression):
            _known(item.symbolIds, nodes, "expression symbol")
        if isinstance(item, Instruction):
            if item.id in all_ids or item.ownerId != fact.ownerId:
                raise ValueError("duplicate instruction ID or incorrect instruction owner")
            all_ids.add(item.id)
            _unique((g.name for g in item.groups), "instruction group")
            _known(item.variableIds, nodes, "instruction variable")
            if any(nodes[key].type not in {"VARIABLE", "FIELD", "PARAMETER", "CONSTANT"} for key in item.variableIds):
                raise ValueError("instruction variable must identify a variable-like node")
            _known(item.callSiteIds, facts, "instruction call site")
            for site_id in item.callSiteIds:
                site = facts[site_id]
                if not isinstance(site, CallSite) or site.ownerId != item.ownerId:
                    raise ValueError("incorrect instruction call site")
    if isinstance(fact, ArgumentFact):
        arg = fact.attrs
        site = facts.get(arg.callSiteId)
        if not isinstance(site, CallSite) or site.ownerId != fact.ownerId or arg.index >= len(site.attrs.arguments):
            raise ValueError("invalid argument binding")
        original = site.attrs.arguments[arg.index]
        if original.expression != arg.expression or original.name != arg.name:
            raise ValueError("argument does not match labeled call site")


def validate_artifact(artifact: AnalysisBundle | GraphSnapshot,
                      sources: Mapping[str, bytes] | None = None) -> None:
    """Raise ValueError on broken integrity. Pass original bytes to verify exact evidence."""
    files = {f.path: f for f in artifact.files}
    _unique((f.path for f in artifact.files), "file")
    languages = _unique(artifact.languages, "language")
    if languages != {f.language for f in files.values()}:
        raise ValueError("languages do not match file inventory")
    source_maps = {}
    if sources is not None:
        if sources.keys() != files.keys():
            raise ValueError("original byte inventory mismatch")
        for path, data in sources.items():
            file = files[path]
            view = SourceBytes(path, data)
            if view.record(file.language, file.parseStatus) != file:
                raise ValueError("source fingerprint or counts mismatch")
            source_maps[path] = view

    for ref in _nested(artifact):
        if not isinstance(ref, SourceReference):
            continue
        file = files.get(ref.file)
        if file is None:
            raise ValueError("unknown evidence file")
        eof_anchor = ref.startByte == ref.endByte == file.sizeBytes
        if ref.endLine > file.lineCount + int(eof_anchor):
            raise ValueError("line range outside file")
        if ref.startByte is not None and ref.endByte is not None:
            if ref.endByte > file.sizeBytes:
                raise ValueError("byte range outside file")
            if sources is not None and source_maps[ref.file].span(ref.startByte, ref.endByte) != ref:
                raise ValueError("line and byte coordinates disagree")

    records = (r for group in (artifact.nodes, artifact.edges, artifact.facts) for r in group)
    ids = _unique((r.id for r in records), "record ID")
    _unique(((e.sourceId, e.targetId, e.type, e.status) for e in artifact.edges), "relationship")
    nodes = {n.id: n for n in artifact.nodes}
    facts = {f.id: f for f in artifact.facts}
    for node in nodes.values():
        if node.language is not None and node.language not in languages:
            raise ValueError("unknown node language")
        if node.source and node.language not in (None, files[node.source.file].language):
            raise ValueError("node and file languages disagree")
        if bool(node.attrs.placeholderKind) != (node.type == "EXTERNAL_SYMBOL"):
            raise ValueError("EXTERNAL_SYMBOL requires explicit placeholder classification")
        if isinstance(artifact, AnalysisBundle) and node.type == "BASIC_BLOCK":
            raise ValueError("CFG basic blocks belong to GraphSnapshot")
    for fact in artifact.facts:
        if files[fact.source.file].language != fact.language:
            raise ValueError("fact and file languages disagree")
        _validate_fact(fact, nodes, facts, ids)
    for edge in artifact.edges:
        _validate_edge(edge, nodes, facts)

    coverage = _unique(((c.language, c.file, c.name) for c in artifact.capabilities), "capability")
    for language in languages:
        if any((language, None, name) not in coverage for name in get_args(CapabilityName)):
            raise ValueError("incomplete language capability matrix")
    for cap in artifact.capabilities:
        if cap.language not in languages:
            raise ValueError("unknown capability language")
        if cap.file and (cap.file not in files or files[cap.file].language != cap.language):
            raise ValueError("invalid capability scope")
    for diag in artifact.diagnostics:
        if diag.source and diag.file and diag.source.file != diag.file:
            raise ValueError("inconsistent diagnostic location")
    if isinstance(artifact, GraphSnapshot):
        if artifact.snapshotId != graph_snapshot_id(artifact, artifact.sourceSnapshotId, artifact.enrichmentVersion):
            raise ValueError("graph fingerprint mismatch")
