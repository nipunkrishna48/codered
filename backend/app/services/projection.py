"""Lossy, confirmed-only GraphData views. Canonical IDs are never assigned by name."""

from collections import defaultdict
from pathlib import Path

from app.analysis.contracts import AnalysisBundle, FileRecord
from app.analysis.identity import file_id
from app.analysis.validation import validate_artifact
from app.graph_engine import GraphIndex
from app.models.schemas import GraphData, GraphEdge, GraphNode, GraphNodeMetrics


def project_graph(bundle: AnalysisBundle, supplemental: list[FileRecord]):
    validate_artifact(bundle)
    files = {f.path: f for f in [*bundle.files, *supplemental]}
    if len(files) != len(bundle.files) + len(supplemental):
        raise ValueError("Overlapping source and supplemental file inventories")
    nodes = {}
    modules = defaultdict(list)
    route_candidates = {f.ownerId for f in bundle.facts if f.kind == "DECORATOR"
                        and f.attrs.receiver in {"app", "router", "bp"}
                        and f.attrs.member in {"route", "get", "post", "put", "patch", "delete"}}
    source_files = {n.id: n.source.file for n in bundle.nodes if n.source}
    for n in bundle.nodes:
        if not n.source or n.type not in {"FILE", "MODULE", "CLASS", "FUNCTION", "METHOD"}:
            continue
        ref = n.source
        metadata = {}
        if n.type == "FILE":
            metadata = {"sha256": files[ref.file].sha256, "parse_method": files[ref.file].parseStatus}
        elif n.type == "MODULE":
            modules[ref.file].append(n.id)
        nodes[n.id] = GraphNode(id=n.id, type=n.type.lower(), name=n.name, label=n.qualifiedName,
                                file_path=ref.file, line_start=ref.startLine, line_end=ref.endLine,
                                language=n.language, signature=n.attrs.signature, metadata=metadata,
                                metrics=GraphNodeMetrics(lines_of_code=ref.endLine - ref.startLine + 1,
                                                         is_entry_point=n.type in {"FUNCTION", "METHOD"} and
                                                         (n.name == "main" or n.id in route_candidates)))
    for f in supplemental:
        key = file_id(f.path)
        nodes[key] = GraphNode(id=key, type="file", name=Path(f.path).name, label=f.path,
                               file_path=f.path, line_end=max(1, f.lineCount), language=f.language,
                               metadata={"sha256": f.sha256, "parse_method": "metadata_only"})

    edges = []
    origins = defaultdict(list)
    dependencies = {}
    sites = {f.id: f for f in bundle.facts}
    for edge in bundle.edges:
        if edge.status != "resolved":
            continue
        source, target = edge.sourceId, edge.targetId
        site_line = min((sites[s].source.startLine for s in edge.attrs.siteIds), default=None)
        if source in nodes and target in nodes and edge.type in {"CONTAINS", "IMPORTS", "CALLS", "EXTENDS"}:
            edges.append(GraphEdge(id=edge.id, source=source, target=target,
                                   type="INHERITS" if edge.type == "EXTENDS" else edge.type,
                                   line=site_line or (edge.evidence[0].startLine if edge.evidence else None),
                                   label=edge.type))
        if edge.type != "IMPORTS" or source not in source_files or target not in source_files:
            continue
        src, dst = source_files[source], source_files[target]
        if src == dst:
            continue
        pairs = [(file_id(src), file_id(dst))]
        # Only files with explicit, unique language modules have module membership,
        # unless the import edge already names its owning module (multi-program
        # files such as COBOL: the COPY owner's module pairs with the target's
        # single module directly).
        src_owner = nodes.get(source)
        if src_owner is not None and src_owner.type == "module" and len(modules[dst]) == 1:
            pairs.append((source, modules[dst][0]))
        elif len(modules[src]) == len(modules[dst]) == 1:
            pairs.append((modules[src][0], modules[dst][0]))
        for parent, child in pairs:
            key = f"view:depends:{parent}:{child}"
            origins[key].append(edge.id)
            if key not in dependencies:
                dependencies[key] = GraphEdge(id=key, source=parent, target=child, type="DEPENDS_ON",
                                              label="Resolved import binding", line=site_line)
    edges.extend(dependencies.values())
    graph = GraphData(nodes=list(nodes.values()), edges=edges)
    index = GraphIndex(graph)
    for node in graph.nodes:
        incoming = {e.source for e in index.get_incoming_edges(node.id) if e.type != "CONTAINS"}
        outgoing = {e.target for e in index.get_outgoing_edges(node.id) if e.type != "CONTAINS"}
        node.metrics.in_degree, node.metrics.out_degree = len(incoming), len(outgoing)
        node.metrics.centrality = round((len(incoming) + len(outgoing)) / max(1, len(nodes) - 1), 4)
    return graph, index, dict(origins)
