"""M5: resolve normalized syntax only after the complete local inventory is indexed."""

from collections import Counter

from .contracts import Diagnostic
from .relationships import Relationships
from .resolve_calls import Calls
from .resolve_imports import Imports, TYPES


VERSION = "m5-static-2"


def resolve(bundle, index, hints):
    relationships = Relationships()
    relationships.fact_refs = {fact.id: fact.source for fact in bundle.facts}
    imports = Imports(bundle, index, hints, relationships)
    calls = Calls(index, imports, relationships)
    for node in bundle.nodes:
        if node.type in TYPES and node.source.file in imports.clean:
            calls.inheritance(node)
    for fact in bundle.facts:
        if fact.kind == "CALL_SITE":
            choice = calls.call(fact)
            relationships.add(index.get(fact.ownerId), "CALLS", fact.attrs.callee, choice, fact.source, fact,
                              choice.support)
    placeholders, edges = relationships.finish()
    for node in placeholders:
        index.add_placeholder(node)
    bundle.nodes = sorted([*bundle.nodes, *placeholders], key=lambda n: n.id)
    bundle.edges = sorted([*bundle.edges, *edges], key=lambda e: e.id)
    counts = Counter(edge.type for edge in edges if edge.status == "unresolved")
    if counts:
        bundle.diagnostics.append(Diagnostic(code="RESOLUTION_INCOMPLETE", severity="info",
                                             message="Some source relationships lack a unique static binding.",
                                             attrs={"unresolvedEdges": dict(sorted(counts.items()))}))
    return relationships.snapshot(bundle.facts, bundle.edges)
