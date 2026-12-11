"""Versioned identities. Inputs are semantic tokens or exact source coordinates."""

import json
from hashlib import sha256

from pydantic import JsonValue, TypeAdapter

from .contracts import (
    Artifact, EdgeKind, FileRecord, NodeKind, Resolution, SourceReference,
    relative_path,
)


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def _id(prefix: str, *parts: object) -> str:
    digest = sha256(_json([prefix, 1, *parts]).encode("utf-8")).hexdigest()
    return f"{prefix}:{digest}"


def file_id(path: str) -> str:
    return _id("file", relative_path(path))


def entity_id(language: str, path: str, namespace: list[str], kind: NodeKind,
              lexical_path: list[str], signature: list[str], occurrence: int = 0) -> str:
    """Use lexical components and signature tokens, never a formatted declaration."""
    if occurrence < 0:
        raise ValueError("negative declaration occurrence")
    return _id("entity", language, relative_path(path), namespace, kind, lexical_path, signature, occurrence)


def fact_id(owner: str, kind: str, source: SourceReference, occurrence: int = 0) -> str:
    if occurrence < 0:
        raise ValueError("negative fact occurrence")
    prefix = "site" if kind in {"CALL_SITE", "IMPORT_SITE"} else "fact"
    return _id(prefix, owner, kind, source.model_dump(exclude_none=True), occurrence)


def edge_id(source: str, target: str, kind: EdgeKind, status: Resolution) -> str:
    return _id("edge", source, target, kind, status)


def source_snapshot_id(files: list[FileRecord], analyzer_version: str, *,
                       versions: dict[str, str], options: dict[str, JsonValue]) -> str:
    """versions includes grammar/query/extraction versions; options includes all other inputs."""
    inputs = TypeAdapter(dict[str, JsonValue]).validate_python(options, strict=True)
    inventory = sorted((f.path, f.language, f.sha256) for f in files)
    return _id("source", "2.0", analyzer_version, inventory, versions, inputs)


def canonical_data(artifact: Artifact) -> dict:
    """Copy before sorting. Never sort adapter-owned arrays or ordered syntax."""
    data = artifact.model_dump(mode="json", exclude_unset=False)
    data["languages"].sort()
    data["files"].sort(key=lambda file: file["path"])
    for key in ("nodes", "edges", "facts"):
        data[key].sort(key=lambda record: record["id"])
    for edge in data["edges"]:
        edge["evidence"].sort(key=_json)
        edge["attrs"]["siteIds"].sort()
        edge["attrs"]["candidateIds"].sort()
    for capability in data["capabilities"]:
        capability["testedConstructs"].sort()
    data["capabilities"].sort(key=lambda cap: (cap["language"], cap["file"] or "", cap["name"]))
    data["diagnostics"].sort(key=_json)
    return data


def canonical_json(artifact: Artifact) -> str:
    return _json(canonical_data(artifact))


def graph_snapshot_id(artifact: Artifact, source_snapshot: str, enrichment_version: str) -> str:
    # Avoid hashing an ID into itself. Hash the complete enriched payload and provenance.
    data = canonical_data(artifact)
    for field in ("snapshotId", "sourceSnapshotId", "enrichmentVersion"):
        data.pop(field, None)
    return _id("graph", source_snapshot, enrichment_version, data)
