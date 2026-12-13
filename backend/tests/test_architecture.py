import sys
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.graph_engine.architecture import ArchitectureAnalyzer
from app.graph_engine.indexes import GraphIndex
from app.models.schemas import GraphData, GraphEdge, GraphNode


def module(node_id: str, path: str) -> GraphNode:
    return GraphNode(
        id=node_id,
        type="module",
        name=Path(path).name,
        label=path,
        file_path=path,
    )


def dependency(edge_id: str, source: str, target: str) -> GraphEdge:
    return GraphEdge(
        id=edge_id,
        source=source,
        target=target,
        type="DEPENDS_ON",
    )


class ArchitectureAnalyzerTests(unittest.TestCase):
    def build_analyzer(
        self,
        modules,
        edges,
        coupling_threshold=5,
        layer_rules=None,
        layer_dependency_rules=None,
        **kwargs,
    ) -> ArchitectureAnalyzer:
        graph = GraphData(nodes=modules, edges=edges)
        return ArchitectureAnalyzer(
            GraphIndex(graph),
            coupling_threshold=coupling_threshold,
            layer_rules=layer_rules,
            layer_dependency_rules=layer_dependency_rules,
            **kwargs,
        )

    def test_simple_dependency_cycle(self) -> None:
        modules = [module("module:a", "app/a"), module("module:b", "app/b")]
        edges = [
            dependency("a-b", "module:a", "module:b"),
            dependency("b-a", "module:b", "module:a"),
        ]
        report = self.build_analyzer(modules, edges).analyze()

        self.assertEqual(report.circular_dependencies, [["module:a", "module:b"]])
        self.assertTrue(
            any(finding.category == "circular_dependency" for finding in report.findings)
        )

        cycle_finding = next(
            finding for finding in report.findings
            if finding.category == "circular_dependency"
        )
        self.assertEqual(
            cycle_finding.evidence["internal_edges"],
            [
                {
                    "edge_id": "a-b",
                    "source": "module:a",
                    "target": "module:b",
                    "source_module": "module:a",
                    "target_module": "module:b",
                    "edge_type": "DEPENDS_ON",
                },
                {
                    "edge_id": "b-a",
                    "source": "module:b",
                    "target": "module:a",
                    "source_module": "module:b",
                    "target_module": "module:a",
                    "edge_type": "DEPENDS_ON",
                },
            ],
        )
        self.assertFalse(cycle_finding.evidence["simple_cycles_enumerated"])

    def test_self_dependency_cycle_evidence(self) -> None:
        modules = [module("module:a", "app/a")]
        edges = [dependency("a-a", "module:a", "module:a")]
        report = self.build_analyzer(modules, edges).analyze()

        self.assertEqual(report.circular_dependencies, [["module:a"]])
        cycle_finding = next(
            finding for finding in report.findings
            if finding.category == "circular_dependency"
        )
        internal_edges = cycle_finding.evidence["internal_edges"]
        self.assertEqual(len(internal_edges), 1)
        self.assertEqual(internal_edges[0]["edge_id"], "a-a")
        self.assertEqual(internal_edges[0]["source"], "module:a")
        self.assertEqual(internal_edges[0]["target"], "module:a")

    def test_multiple_dependency_cycles(self) -> None:
        modules = [
            module("module:a", "app/a"),
            module("module:b", "app/b"),
            module("module:c", "app/c"),
            module("module:d", "app/d"),
        ]
        edges = [
            dependency("a-b", "module:a", "module:b"),
            dependency("b-a", "module:b", "module:a"),
            dependency("c-d", "module:c", "module:d"),
            dependency("d-c", "module:d", "module:c"),
        ]

        cycles = self.build_analyzer(modules, edges).detect_circular_dependencies()

        self.assertEqual(
            cycles,
            [["module:a", "module:b"], ["module:c", "module:d"]],
        )

    def test_no_cycles(self) -> None:
        analyzer = self.build_analyzer(
            [module("module:a", "app/a"), module("module:b", "app/b")],
            [dependency("a-b", "module:a", "module:b")],
        )

        self.assertEqual(analyzer.detect_circular_dependencies(), [])

    def test_duplicate_cycle_prevention(self) -> None:
        modules = [module("module:a", "app/a"), module("module:b", "app/b")]
        edges = [
            dependency("a-b", "module:a", "module:b"),
            dependency("b-a", "module:b", "module:a"),
        ]
        cycles = self.build_analyzer(modules, edges).detect_cycles()

        self.assertEqual(cycles, [["module:a", "module:b"]])

    def test_incoming_and_outgoing_coupling(self) -> None:
        modules = [
            module("module:a", "app/a"),
            module("module:b", "app/b"),
            module("module:c", "app/c"),
        ]
        edges = [
            dependency("a-b", "module:a", "module:b"),
            dependency("c-b", "module:c", "module:b"),
        ]
        metrics = self.build_analyzer(modules, edges).get_coupling_metrics()

        self.assertEqual(
            metrics["module:b"],
            {"incoming": 2, "outgoing": 0, "total": 2},
        )
        self.assertEqual(
            metrics["module:a"],
            {"incoming": 0, "outgoing": 1, "total": 1},
        )

    def test_highly_coupled_modules(self) -> None:
        modules = [
            module("module:a", "app/a"),
            module("module:b", "app/b"),
            module("module:c", "app/c"),
        ]
        edges = [
            dependency("a-b", "module:a", "module:b"),
            dependency("c-b", "module:c", "module:b"),
            dependency("b-a", "module:b", "module:a"),
        ]
        analyzer = self.build_analyzer(modules, edges, coupling_threshold=2)

        self.assertEqual(analyzer.find_highly_coupled_modules(), ["module:b"])

    def test_no_dependency_edges_disables_isolated_module_results(self) -> None:
        modules = [
            module("module:a", "app/a"),
            module("module:b", "app/b"),
        ]
        analyzer = self.build_analyzer(modules, [])
        report = analyzer.analyze()

        self.assertEqual(analyzer.find_isolated_modules(), [])
        self.assertFalse(report.dependency_data_available)
        self.assertEqual(report.isolated_modules, [])

    def test_some_dependencies_detect_disconnected_isolated_module(self) -> None:
        modules = [
            module("module:a", "app/a"),
            module("module:b", "app/b"),
            module("module:c", "app/c"),
        ]
        edges = [dependency("a-b", "module:a", "module:b")]
        report = self.build_analyzer(modules, edges).analyze()

        self.assertTrue(report.dependency_data_available)
        self.assertEqual(report.isolated_modules, ["module:c"])
        self.assertTrue(
            any(
                finding.category == "isolated_module"
                and finding.affected_nodes == ["module:c"]
                for finding in report.findings
            )
        )

    def test_all_modules_connected_without_isolated_modules(self) -> None:
        modules = [
            module("module:a", "app/a"),
            module("module:b", "app/b"),
        ]
        edges = [dependency("a-b", "module:a", "module:b")]
        report = self.build_analyzer(modules, edges).analyze()

        self.assertTrue(report.dependency_data_available)
        self.assertEqual(report.isolated_modules, [])

    def test_configurable_coupling_thresholds(self) -> None:
        modules = [
            module("module:a", "app/a"),
            module("module:b", "app/b"),
            module("module:c", "app/c"),
        ]
        edges = [
            dependency("a-b", "module:a", "module:b"),
            dependency("b-c", "module:b", "module:c"),
            dependency("c-b", "module:c", "module:b"),
        ]
        analyzer = self.build_analyzer(
            modules,
            edges,
            incoming_coupling_threshold=2,
            outgoing_coupling_threshold=2,
        )

        self.assertEqual(analyzer.find_highly_coupled_modules(), ["module:b"])

    def test_layer_assignment(self) -> None:
        modules = [
            module("module:api", "app/api"),
            module("module:services", "app/services"),
        ]
        analyzer = self.build_analyzer(
            modules,
            [],
            layer_rules={
                "api": ["app/api*"],
                "services": ["app/services*"],
            },
        )

        assignments = analyzer.assign_layers()

        self.assertEqual(assignments["module:api"], "api")
        self.assertEqual(assignments["module:services"], "services")

    def test_uncertain_layer_assignment(self) -> None:
        modules = [module("module:shared", "app/shared")]
        analyzer = self.build_analyzer(modules, [])

        assignments = analyzer.assign_layers()

        self.assertIsNone(assignments["module:shared"])

    def test_valid_layer_dependencies(self) -> None:
        modules = [
            module("module:api", "app/api"),
            module("module:services", "app/services"),
        ]
        analyzer = self.build_analyzer(
            modules,
            [dependency("api-services", "module:api", "module:services")],
            layer_rules={
                "api": ["app/api*"],
                "services": ["app/services*"],
            },
            layer_dependency_rules={"api": ["services"]},
        )

        self.assertEqual(analyzer.detect_architectural_violations(), [])

    def test_invalid_layer_dependencies(self) -> None:
        modules = [
            module("module:api", "app/api"),
            module("module:data", "app/data"),
        ]
        analyzer = self.build_analyzer(
            modules,
            [dependency("api-data", "module:api", "module:data")],
            layer_rules={
                "api": ["app/api*"],
                "data": ["app/data*"],
            },
            layer_dependency_rules={"api": ["domain"]},
        )

        violations = analyzer.detect_architectural_violations()

        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0].affected_nodes, ["module:api", "module:data"])
        self.assertEqual(violations[0].evidence["target_layer"], "data")

    def test_empty_graph(self) -> None:
        analyzer = self.build_analyzer([], [])
        report = analyzer.analyze()

        self.assertEqual(report.total_modules, 0)
        self.assertEqual(report.total_dependencies, 0)
        self.assertEqual(report.circular_dependencies, [])
        self.assertEqual(report.highly_coupled_modules, [])
        self.assertEqual(report.isolated_modules, [])
        self.assertEqual(report.findings, [])

    def test_deterministic_output(self) -> None:
        modules = [
            module("module:b", "app/b"),
            module("module:a", "app/a"),
        ]
        edges = [
            dependency("b-a", "module:b", "module:a"),
            dependency("a-b", "module:a", "module:b"),
        ]
        graph = GraphData(nodes=modules, edges=edges)

        first = ArchitectureAnalyzer(GraphIndex(graph)).analyze()
        second = ArchitectureAnalyzer(GraphIndex(graph)).analyze()

        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
