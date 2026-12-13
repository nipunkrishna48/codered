"""Coordinate source, manifest and graph intelligence without executing project code."""

from collections import Counter
from dataclasses import asdict
from pathlib import Path

from app.analysis.pipeline import analyze_repository_indexed
from app.graph_engine import ArchitectureAnalyzer, WorkflowAnalyzer
from app.models.schemas import AnalysisSummary, ConnectedModuleStat, FileTreeNode, GraphData, LanguageStat
from app.services.analyzer import _build_execution_flows, _now_iso, build_file_tree
from app.services.projection import project_graph
from app.services.parser import CONFIG_FILENAMES, record_config_frameworks, record_import_framework
from app.services.workspace import OPTIONS, SUPPLEMENTAL_TYPES, approved_workspace
from project_intelligence.manifests.scanner import MANIFEST_NAMES
from project_intelligence.services.pipeline import inspect_manifest_inventory


def _rank(nodes):
    ranked = sorted(nodes, key=lambda n: (-n.metrics.centrality, n.id))
    return [ConnectedModuleStat(id=n.id, name=n.label, file_path=n.file_path, in_degree=n.metrics.in_degree,
                                out_degree=n.metrics.out_degree, centrality=n.metrics.centrality,
                                total_connections=n.metrics.in_degree + n.metrics.out_degree,
                                reason="Distinct incoming and outgoing static dependencies")
            for n in ranked[:8] if n.metrics.in_degree or n.metrics.out_degree]


def analyze_workspace(project_id: str, project_name: str, root: Path, is_demo: bool = False) -> dict:
    root = approved_workspace(project_id, root)
    supplemental, texts = [], {}
    framework_tags = set()

    def collect(item):
        supplemental.append(item.record)
        name = Path(item.record.path).name
        if item.record.language == "COBOL":
            text = item.source.data.decode("utf-8", errors="ignore").upper()
            if "EXEC CICS" in text:
                framework_tags.add("CICS")
            if "EXEC SQL" in text:
                framework_tags.add("Embedded SQL")
        if name in MANIFEST_NAMES or name == "requirements.txt":
            text = item.source.data.decode()
            record_config_frameworks(name, text, framework_tags)
            if name in MANIFEST_NAMES:
                texts[item.record.path] = text

    # One traversal. No manifest fields currently justify non-default resolver hints.
    result = analyze_repository_indexed(root, OPTIONS, supplemental_types=SUPPLEMENTAL_TYPES,
                                        on_supplemental=collect)
    bundle = result.bundle  # producer checked original spans, then validated post-resolution
    for fact in bundle.facts:
        if fact.kind == "IMPORT_SITE":
            record_import_framework(fact.language, fact.attrs.module, framework_tags)
    project = inspect_manifest_inventory(texts)
    del texts
    graph, index, origins = project_graph(bundle, supplemental)
    entries = WorkflowAnalyzer(index).discover_entry_points()
    flows = _build_execution_flows(index.nodes_by_id, graph.edges, entries)
    architecture = ArchitectureAnalyzer(index)
    try:
        architecture_report = asdict(architecture.analyze())
    except RecursionError:  # the existing SCC implementation uses a recursive DFS
        architecture_report = None
        project["diagnostics"].append({"code": "ARCHITECTURE_DEPTH_LIMIT"})

    records = sorted([*bundle.files, *supplemental], key=lambda f: f.path)
    counts = Counter(f.language for f in records)
    lines = Counter()
    for record in records:
        lines[record.language] += record.lineCount
    total_lines = sum(lines.values())
    symbols = Counter(n.file_path for n in graph.nodes if n.type in {"class", "method", "function"})
    tree = build_file_tree([
        FileTreeNode(name=Path(f.path).name, path=f.path, type="file", language=f.language,
                     size=f.sizeBytes, lines=f.lineCount, symbol_count=symbols[f.path]) for f in records
    ])
    kinds = Counter(n.type for n in graph.nodes)
    call_edges = index.get_edges_by_type("CALLS")
    call_ids = {key for e in call_edges for key in (e.source, e.target)}
    dependencies = index.get_edges_by_type("DEPENDS_ON")
    incomplete = (bool(project["diagnostics"]) or any(d.severity != "info" for d in bundle.diagnostics)
                  or any(f.parseStatus != "parsed" for f in bundle.files))
    status = "partial" if incomplete else "completed"
    summary = AnalysisSummary(
        project_id=project_id, project_name=project_name, is_demo=is_demo, total_files=len(records),
        source_files=len(bundle.files), total_lines=total_lines, total_functions=kinds["function"],
        total_classes=kinds["class"], total_methods=kinds["method"], total_dependencies=len(dependencies),
        total_calls=len(call_edges), confirmed_edges=len(graph.edges), inferred_edges=0,
        languages=[LanguageStat(language=lang, files=num, lines=lines[lang],
                                percentage=round(100 * lines[lang] / max(1, total_lines), 1))
                   for lang, num in counts.most_common()],
        frameworks=sorted(framework_tags | {m["name"] for m in project["frameworks"]}),
        entry_points=[{"node_id": n.id, "file_path": n.file_path, "name": n.label,
                       "reason": "Potential entry from static call graph"} for n in entries],
        config_files=[f.path for f in records if Path(f.path).name in CONFIG_FILENAMES | MANIFEST_NAMES],
        most_connected_modules=_rank(index.get_nodes_by_type("file")), critical_components=_rank(graph.nodes),
        recent_activity=[{"step": status, "detail": "M5.1 source, manifest and graph analysis",
                          "timestamp": _now_iso()}])
    project.update(sourceSnapshotId=bundle.snapshotId, analysisStatus=status, projection="confirmed-internal-v1",
                   manifestHashes={f.path: f.sha256 for f in supplemental if Path(f.path).name in MANIFEST_NAMES},
                   architecture=architecture_report, dependencyOrigins=origins,
                   sourceDiagnosticCounts=result.inventory.diagnostic_counts)
    return {
        "summary": summary.model_dump() | {"engine": "unified-i1", "analysis_status": status,
                                           "source_snapshot_id": bundle.snapshotId},
        "graph": graph.model_dump(),
        "dependencies": GraphData(nodes=[n for n in graph.nodes if n.type in {"file", "module"}],
                                  edges=dependencies).model_dump(),
        "call_graph": GraphData(nodes=[n for n in graph.nodes if n.type in {"function", "method"} or n.id in call_ids],
                                edges=call_edges).model_dump(),
        "execution_flow": flows.model_dump(), "files": {"tree": tree, "file_count": len(records)},
        "bundle": bundle, "intelligence": project,
    }
