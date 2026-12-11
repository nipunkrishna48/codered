import sys
import unittest
from pathlib import Path
from typing import Optional
from unittest.mock import patch


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.graph_engine.change_impact import ChangeImpactAnalyzer
from app.graph_engine.indexes import GraphIndex
from app.main import get_project_impact
from app.models.schemas import GraphData, GraphEdge, GraphNode


def graph_node(
    node_id: str,
    node_type: str = "function",
    file_path: Optional[str] = None,
) -> GraphNode:
    return GraphNode(
        id=node_id,
        type=node_type,
        name=node_id,
        label=node_id,
        file_path=file_path or f"src/{node_id}.py",
    )


def graph_edge(
    edge_id: str,
    source: str,
    target: str,
    edge_type: str,
    inferred: bool = False,
) -> GraphEdge:
    return GraphEdge(
        id=edge_id,
        source=source,
        target=target,
        type=edge_type,
        inferred=inferred,
    )


class ChangeImpactAnalyzerTests(unittest.TestCase):
    def build_analyzer(self, nodes, edges, **kwargs) -> ChangeImpactAnalyzer:
        return ChangeImpactAnalyzer(GraphIndex(GraphData(nodes=nodes, edges=edges)), **kwargs)

    def test_direct_and_indirect_dependents(self) -> None:
        analyzer = self.build_analyzer(
            [graph_node("changed"), graph_node("direct"), graph_node("indirect")],
            [
                graph_edge("direct-changed", "direct", "changed", "CALLS"),
                graph_edge("indirect-direct", "indirect", "direct", "CALLS"),
            ],
        )

        report = analyzer.analyze_node_change("changed")

        self.assertEqual([item.affected_node.id for item in report.directly_affected], ["direct"])
        self.assertEqual([item.affected_node.id for item in report.indirectly_affected], ["indirect"])
        self.assertEqual(report.directly_affected[0].path_node_ids, ["changed", "direct"])
        self.assertEqual(report.indirectly_affected[0].path_node_ids, ["changed", "direct", "indirect"])
        self.assertEqual(report.indirectly_affected[0].relationship_types, ["CALLS", "CALLS"])

    def test_direction_is_dependent_to_dependency(self) -> None:
        analyzer = self.build_analyzer(
            [graph_node("dependency"), graph_node("dependent")],
            [graph_edge("dependent-target", "dependent", "dependency", "CALLS")],
        )

        self.assertEqual(
            [node.id for node in analyzer.get_direct_dependents("dependency")],
            ["dependent"],
        )
        self.assertEqual(
            [item.affected_node.id for item in analyzer.analyze_node_change("dependency").all_affected],
            ["dependent"],
        )
        self.assertEqual(analyzer.analyze_node_change("dependent").all_affected, [])

    def test_relationship_semantics_and_contains_exclusion(self) -> None:
        nodes = [
            graph_node("target"),
            graph_node("caller"),
            graph_node("importer", "file"),
            graph_node("module_dependent", "module"),
            graph_node("subclass", "class"),
            graph_node("container", "file"),
            graph_node("contained", "function"),
        ]
        edges = [
            graph_edge("calls", "caller", "target", "CALLS"),
            graph_edge("imports", "importer", "target", "IMPORTS"),
            graph_edge("depends", "module_dependent", "target", "DEPENDS_ON"),
            graph_edge("inherits", "subclass", "target", "INHERITS"),
            graph_edge("contains", "container", "target", "CONTAINS"),
            graph_edge("contains-target", "container", "contained", "CONTAINS"),
        ]
        analyzer = self.build_analyzer(nodes, edges)

        impacts = analyzer.analyze_node_change("target")

        self.assertEqual(
            {item.affected_node.id for item in impacts.directly_affected},
            {"caller", "importer", "module_dependent", "subclass"},
        )
        self.assertNotIn("container", {item.affected_node.id for item in impacts.all_affected})
        self.assertEqual(
            [node.id for node in analyzer.get_direct_dependents("target")],
            ["caller", "importer", "module_dependent", "subclass"],
        )

    def test_contains_can_be_enabled_explicitly(self) -> None:
        analyzer = self.build_analyzer(
            [graph_node("file", "file"), graph_node("symbol")],
            [graph_edge("contains", "file", "symbol", "CONTAINS")],
            relationship_types=["CONTAINS"],
        )

        self.assertEqual(
            [item.affected_node.id for item in analyzer.analyze_node_change("symbol").all_affected],
            ["file"],
        )

    def test_deterministic_explanation_and_multiple_shortest_paths(self) -> None:
        analyzer = self.build_analyzer(
            [
                graph_node("changed"),
                graph_node("via_a"),
                graph_node("via_b"),
                graph_node("dependent"),
            ],
            [
                graph_edge("a-changed", "via_a", "changed", "CALLS"),
                graph_edge("b-changed", "via_b", "changed", "CALLS"),
                graph_edge("dependent-b", "dependent", "via_b", "CALLS"),
                graph_edge("dependent-a", "dependent", "via_a", "CALLS"),
            ],
        )

        first = analyzer.analyze_node_change("changed")
        second = analyzer.analyze_node_change("changed")
        impact = next(
            item for item in first.all_affected
            if item.affected_node.id == "dependent"
        )

        self.assertEqual(first, second)
        self.assertEqual(impact.path_node_ids, ["changed", "via_a", "dependent"])

    def test_equal_length_path_prefers_confirmed_edges(self) -> None:
        analyzer = self.build_analyzer(
            [
                graph_node("changed"),
                graph_node("via_a"),
                graph_node("via_b"),
                graph_node("dependent"),
            ],
            [
                graph_edge("a-changed", "via_a", "changed", "CALLS", inferred=True),
                graph_edge("b-changed", "via_b", "changed", "CALLS"),
                graph_edge("dependent-a", "dependent", "via_a", "CALLS"),
                graph_edge("dependent-b", "dependent", "via_b", "CALLS"),
            ],
        )

        report = analyzer.analyze_node_change("changed")
        impact = next(
            item for item in report.all_affected
            if item.affected_node.id == "dependent"
        )

        self.assertEqual(impact.distance, 2)
        self.assertEqual(impact.path_node_ids, ["changed", "via_b", "dependent"])
        self.assertFalse(impact.inferred)

    def test_cycles_and_duplicate_prevention(self) -> None:
        analyzer = self.build_analyzer(
            [graph_node("changed"), graph_node("a"), graph_node("b")],
            [
                graph_edge("a-changed", "a", "changed", "CALLS"),
                graph_edge("b-a", "b", "a", "CALLS"),
                graph_edge("changed-b", "changed", "b", "CALLS"),
                graph_edge("b-changed", "b", "changed", "CALLS"),
            ],
        )

        report = analyzer.analyze_node_change("changed")

        self.assertEqual([item.affected_node.id for item in report.all_affected], ["a", "b"])
        self.assertEqual(len({item.affected_node.id for item in report.all_affected}), 2)

    def test_max_depth_boundaries(self) -> None:
        analyzer = self.build_analyzer(
            [graph_node("changed"), graph_node("direct"), graph_node("indirect")],
            [
                graph_edge("direct-changed", "direct", "changed", "CALLS"),
                graph_edge("indirect-direct", "indirect", "direct", "CALLS"),
            ],
        )

        self.assertEqual(analyzer.analyze_node_change("changed", max_depth=0).affected_count, 0)
        self.assertEqual(analyzer.analyze_node_change("changed", max_depth=1).affected_count, 1)

    def test_invalid_depth_and_unknown_node(self) -> None:
        analyzer = self.build_analyzer([graph_node("changed")], [])

        self.assertIsNone(analyzer.analyze_node_change("missing").changed_node)
        self.assertEqual(analyzer.get_direct_dependents("missing"), [])
        for invalid_depth in (-1, True, 1.5, "2"):
            with self.subTest(max_depth=invalid_depth):
                with self.assertRaisesRegex(ValueError, "max_depth"):
                    analyzer.analyze_node_change("changed", max_depth=invalid_depth)
                with self.assertRaisesRegex(ValueError, "max_depth"):
                    analyzer.analyze_node_change("missing", max_depth=invalid_depth)

    def test_file_impact_deduplicates_and_preserves_causes(self) -> None:
        nodes = [
            graph_node("file", "file", "src/changed.py"),
            graph_node("symbol_a", "function", "src/changed.py"),
            graph_node("symbol_b", "function", "src/changed.py"),
            graph_node("caller", "function", "src/caller.py"),
        ]
        edges = [
            graph_edge("contains-a", "file", "symbol_a", "CONTAINS"),
            graph_edge("contains-b", "file", "symbol_b", "CONTAINS"),
            graph_edge("caller-a", "caller", "symbol_a", "CALLS"),
            graph_edge("caller-b", "caller", "symbol_b", "IMPORTS"),
        ]
        analyzer = self.build_analyzer(nodes, edges)

        report = analyzer.analyze_file_change("src/changed.py")

        self.assertIs(report.changed_node, nodes[0])
        self.assertEqual([item.affected_node.id for item in report.all_affected], ["caller"])
        self.assertEqual(
            report.all_affected[0].caused_by_node_ids,
            ["symbol_a", "symbol_b"],
        )
        self.assertEqual(report.affected_count, 1)

    def test_file_change_without_file_node_does_not_fabricate_one(self) -> None:
        analyzer = self.build_analyzer(
            [
                graph_node("symbol", "function", "src/module.py"),
                graph_node("caller", "function", "src/caller.py"),
            ],
            [graph_edge("caller-symbol", "caller", "symbol", "CALLS")],
        )

        report = analyzer.analyze_file_change("src/module.py")

        self.assertIsNone(report.changed_node)
        self.assertEqual([node.id for node in report.changed_nodes], ["symbol"])
        self.assertEqual([item.affected_node.id for item in report.all_affected], ["caller"])

    def test_file_change_does_not_count_changed_symbols_as_impacts(self) -> None:
        analyzer = self.build_analyzer(
            [
                graph_node("symbol_a", "function", "src/changed.py"),
                graph_node("symbol_b", "function", "src/changed.py"),
            ],
            [graph_edge("a-b", "symbol_a", "symbol_b", "CALLS")],
        )

        report = analyzer.analyze_file_change("src/changed.py")

        self.assertEqual(report.all_affected, [])
        self.assertEqual(report.changed_nodes, sorted(report.changed_nodes, key=lambda node: node.id))

    def test_empty_graph_and_missing_file(self) -> None:
        analyzer = self.build_analyzer([], [])

        self.assertEqual(analyzer.analyze_node_change("missing").affected_count, 0)
        self.assertEqual(analyzer.analyze_file_change("missing.py").affected_count, 0)

    def test_risk_classification_boundaries(self) -> None:
        for dependent_count, expected in ((0, "low"), (1, "low"), (2, "medium"), (3, "high"), (5, "critical")):
            with self.subTest(dependent_count=dependent_count):
                nodes = [graph_node("target")] + [
                    graph_node(f"dependent_{index}")
                    for index in range(dependent_count)
                ]
                edges = [
                    graph_edge(
                        f"edge_{index}",
                        f"dependent_{index}",
                        "target",
                        "CALLS",
                    )
                    for index in range(dependent_count)
                ]
                report = self.build_analyzer(nodes, edges).analyze_node_change("target")
                self.assertEqual(report.risk_level, expected)
                self.assertIn("Static heuristic", report.risk_rationale)

        for dependent_count, expected in ((5, "high"), (10, "critical")):
            with self.subTest(chain_affected_count=dependent_count):
                nodes = [graph_node("target")] + [
                    graph_node(f"chain_{index}")
                    for index in range(dependent_count)
                ]
                edges = [
                    graph_edge(
                        f"chain_edge_{index}",
                        f"chain_{index}",
                        "target" if index == 0 else f"chain_{index - 1}",
                        "CALLS",
                    )
                    for index in range(dependent_count)
                ]
                report = self.build_analyzer(nodes, edges).analyze_node_change("target")
                self.assertEqual(report.affected_count, dependent_count)
                self.assertEqual(report.risk_level, expected)

    def test_impact_summary(self) -> None:
        analyzer = self.build_analyzer(
            [graph_node("target"), graph_node("caller")],
            [graph_edge("caller-target", "caller", "target", "CALLS")],
        )

        summary = analyzer.get_impact_summary("target")

        self.assertEqual(summary.direct_count, 1)
        self.assertEqual(summary.indirect_count, 0)
        self.assertEqual(summary.affected_count, 1)
        self.assertEqual(summary.maximum_impact_depth, 1)
        self.assertEqual(summary.risk_level, "low")

    def test_existing_impact_endpoint_response_contract(self) -> None:
        graph = GraphData(
            nodes=[graph_node("target"), graph_node("caller")],
            edges=[graph_edge("caller-target", "caller", "target", "CALLS")],
        )
        analysis_blob = {"graph": graph.model_dump()}

        with patch("app.main._require_analysis", return_value=analysis_blob):
            response = get_project_impact("project", "target")

        self.assertEqual(
            set(response.model_dump()),
            {
                "target",
                "direct_impacts",
                "indirect_impacts",
                "uncertain_impacts",
                "total_affected",
                "affected_files",
                "risk_level",
                "summary",
            },
        )
        self.assertEqual(response.total_affected, 1)
        self.assertEqual([item.node_id for item in response.direct_impacts], ["caller"])

    def test_file_impact_paths_preserve_legacy_file_prefix(self) -> None:
        graph = GraphData(
            nodes=[
                graph_node("file", "file", "src/changed.py"),
                graph_node("symbol", "function", "src/changed.py"),
                graph_node("file_dependent", "function", "src/file_dependent.py"),
                graph_node("symbol_dependent", "function", "src/symbol_dependent.py"),
                graph_node("indirect", "function", "src/indirect.py"),
            ],
            edges=[
                graph_edge("contains-symbol", "file", "symbol", "CONTAINS"),
                graph_edge("file-dependency", "file_dependent", "file", "CALLS"),
                graph_edge("symbol-dependency", "symbol_dependent", "symbol", "CALLS"),
                graph_edge("indirect-dependency", "indirect", "symbol_dependent", "CALLS"),
            ],
        )

        with patch(
            "app.main._require_analysis",
            return_value={"graph": graph.model_dump()},
        ):
            response = get_project_impact("project", "file")

        direct = {item.node_id: item for item in response.direct_impacts}
        indirect = {item.node_id: item for item in response.indirect_impacts}

        self.assertEqual(response.total_affected, 3)
        self.assertEqual(response.risk_level, "medium")
        self.assertEqual(direct["file_dependent"].path, ["file", "file_dependent"])
        self.assertEqual(
            direct["symbol_dependent"].path,
            ["file", "symbol", "symbol_dependent"],
        )
        self.assertEqual(
            direct["symbol_dependent"].path_labels,
            ["file", "symbol", "symbol_dependent"],
        )
        self.assertEqual(direct["symbol_dependent"].distance, 1)
        self.assertEqual(
            direct["symbol_dependent"].reason,
            "CALLS dependency on symbol",
        )
        self.assertEqual(
            indirect["indirect"].path,
            ["file", "symbol", "symbol_dependent", "indirect"],
        )
        self.assertEqual(indirect["indirect"].distance, 2)

    def test_file_endpoint_only_seeds_explicitly_contained_nodes(self) -> None:
        graph = GraphData(
            nodes=[
                graph_node("file", "file", "src/changed.py"),
                graph_node("contained", "function", "src/changed.py"),
                graph_node("uncontained", "function", "src/changed.py"),
                graph_node("file_dependent", "function", "src/file_dependent.py"),
                graph_node("contained_dependent", "function", "src/contained_dependent.py"),
                graph_node("uncontained_dependent", "function", "src/uncontained_dependent.py"),
            ],
            edges=[
                graph_edge("contains", "file", "contained", "CONTAINS"),
                graph_edge("file-dependency", "file_dependent", "file", "CALLS"),
                graph_edge("contained-dependency", "contained_dependent", "contained", "CALLS"),
                graph_edge("uncontained-dependency", "uncontained_dependent", "uncontained", "CALLS"),
            ],
        )

        with patch(
            "app.main._require_analysis",
            return_value={"graph": graph.model_dump()},
        ):
            response = get_project_impact("project", "file")

        direct_ids = {item.node_id for item in response.direct_impacts}
        self.assertEqual(direct_ids, {"file_dependent", "contained_dependent"})
        self.assertEqual(response.indirect_impacts, [])
        self.assertEqual(response.uncertain_impacts, [])
        self.assertEqual(response.total_affected, 2)
        self.assertEqual(response.risk_level, "medium")
        contained_impact = next(
            item for item in response.direct_impacts
            if item.node_id == "contained_dependent"
        )
        self.assertEqual(
            contained_impact.path,
            ["file", "contained", "contained_dependent"],
        )
        self.assertEqual(contained_impact.distance, 1)


if __name__ == "__main__":
    unittest.main()
