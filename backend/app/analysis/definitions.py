"""Normalized entity construction shared by language extractors (M3)."""

from collections import Counter
from contextlib import contextmanager

from pydantic import Field

from .contracts import Diagnostic, Edge, Fact, JsonValue, Node, NodeAttrs, Record, SourceReference
from .identity import edge_id, entity_id, file_id
from .source import SourceBytes


class LocalExtraction(Record):
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
    facts: list[Fact] = Field(default_factory=list)
    diagnostics: list[Diagnostic] = Field(default_factory=list, exclude=True)


def bounded_text(text: str | None, limit: int = 256) -> str | None:
    if text is None:
        return None
    flat = " ".join(text.split())
    return flat[:limit] if flat else None


def damaged_ranges(regions: tuple[SourceReference, ...]) -> tuple[tuple[int, int], ...]:
    return tuple((r.startByte, r.endByte) for r in regions if r.startByte is not None and r.endByte is not None)


def intersects(start: int, end: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    for low, high in ranges:
        if low == high:  # Zero-width missing-token anchor.
            if start <= low <= end:
                return True
        elif start < high and low < end:
            return True
    return False


def file_node(source: SourceBytes, language: str) -> Node:
    return Node(
        id=file_id(source.path), type="FILE", name=source.path[-512:], qualifiedName=source.path[-512:],
        language=language, source=source.span(0, len(source.data)), attrs=NodeAttrs(),
    )


class Builder:
    """Assigns M0 identities with deterministic per-key occurrence discriminators."""

    def __init__(self, source: SourceBytes, language: str):
        self.source = source
        self.language = language
        self.nodes: list[Node] = []
        self.edges: list[Edge] = []
        self._seen: Counter[tuple] = Counter()
        self._edge_ids: set[str] = set()
        self._block_paths: dict[str, tuple[int, ...]] = {}
        self._block_counts: Counter[tuple] = Counter()
        self._block_ranges: dict[str, list[list[int]]] = {}

    @contextmanager
    def block(self, owner: str, ref=None):
        """Block ordinals are lexical, independent of lines and other owners."""
        outer = self._block_paths.get(owner, ())
        ranges = self._block_ranges.get(owner, [])
        if ref is None:  # Function-scoped var declaration.
            self._block_paths[owner] = ()
            self._block_ranges[owner] = []
        else:
            key = owner, outer
            self._block_counts[key] += 1
            self._block_paths[owner] = (*outer, self._block_counts[key])
            self._block_ranges[owner] = [*ranges, [ref.startByte, ref.endByte]]
        try:
            yield
        finally:
            self._block_paths[owner] = outer
            self._block_ranges[owner] = ranges

    def span(self, start: int, end: int) -> SourceReference:
        return self.source.span(start, end)

    def add(self, kind: str, name: str, qualified: str, parent_id: str | None,
            ref: SourceReference, construct: str, namespace: list[str],
            lexical_path: list[str], signature_tokens: list[str],
            signature_text: str | None = None, extensions: dict[str, JsonValue] | None = None) -> Node:
        # In particular, x in f(int x) and x in f(String x) belong to
        # different signatures even if the two declarations trade positions.
        namespace = [*namespace, parent_id] if parent_id else namespace
        blocks = self._block_paths.get(parent_id, ())
        if blocks:
            namespace.extend(f"block:{n}" for n in blocks)
            extensions = {**(extensions or {}), "lexicalBlocks": list(blocks),
                          "lexicalBlockRanges": self._block_ranges[parent_id]}
        key = (kind, tuple(namespace), tuple(lexical_path), tuple(signature_tokens))
        occurrence = self._seen[key]
        self._seen[key] += 1
        node_id = entity_id(self.language, self.source.path, list(namespace), kind,
                            list(lexical_path), list(signature_tokens), occurrence)
        attrs = NodeAttrs(constructType=construct,
                          signature=bounded_text(signature_text, 1024) if signature_text else None,
                          extensions=extensions or {})
        node = Node(id=node_id, type=kind, name=name[:512], qualifiedName=qualified[-512:],
                    language=self.language, source=ref, attrs=attrs)
        self.nodes.append(node)
        if parent_id is not None:
            eid = edge_id(parent_id, node_id, "CONTAINS", "resolved")
            if eid not in self._edge_ids:
                self._edge_ids.add(eid)
                self.edges.append(Edge(id=eid, sourceId=parent_id, targetId=node_id, type="CONTAINS",
                                       status="resolved", evidence=[ref], attrs={}))
        return node

    def extraction(self) -> LocalExtraction:
        return LocalExtraction(nodes=self.nodes, edges=self.edges, facts=[])
