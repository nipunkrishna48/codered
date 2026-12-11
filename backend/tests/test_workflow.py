import sys
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.graph_engine.indexes import GraphIndex
from app.graph_engine.workflow import WorkflowAnalyzer
from app.models.schemas import GraphData, GraphEdge, GraphNode, GraphNodeMetrics


def function(
    node_id: str,
    node_type: str = "function",
    entry_point: bool = False,
) -> GraphNode:
    return GraphNode(
        id=node_id,
        type=node_type,
        name=node_id,
        label=node_id,
        file_path=f"src/{node_id}.py",
        metrics=GraphNodeMetrics(is_entry_point=entry_point),
    )


def relationship(
    edge_id: str,
    source: str,
    target: str,
    edge_type: str = "CALLS",
) -> GraphEdge:
    return GraphEdge(
        id=edge_id,
        source=source,
        target=target,
        type=edge_type,
    )


class WorkflowAnalyzerTests(unittest.TestCase):
    def setUp(self) -> None:
        nodes = [
            function("entry_a"),
            function("entry_b"),
            function("shared"),
            function("leaf"),
            function("isolated"),
            function("main", entry_point=True),
            function("file_node", node_type="file"),
        ]
        edges = [
            relationship("a-shared", "entry_a", "shared"),
            relationship("b-shared", "entry_b", "shared"),
            relationship("shared-leaf", "shared", "leaf"),
            relationship("entry-file", "entry_a", "file_node"),
            relationship("file-main", "file_node", "main"),
            relationship("main-import", "main", "isolated", "IMPORTS"),
        ]
        self.graph = GraphData(nodes=nodes, edges=edges)
        self.index = GraphIndex(self.graph)
        self.analyzer = WorkflowAnalyzer(self.index)

    def ids(self, nodes):
        return [node.id for node in nodes]

    def test_entry_points_use_incoming_calls_evidence(self) -> None:
        entries = self.analyzer.discover_entry_points()

        self.assertEqual(self.ids(entries), ["entry_a", "entry_b", "main"])
        self.assertNotIn("isolated", self.ids(entries))
        self.assertNotIn("shared", self.ids(entries))

    def test_entry_point_order_is_deterministic(self) -> None:
        first = self.ids(self.analyzer.discover_entry_points())
        second = self.ids(self.analyzer.discover_entry_points())

        self.assertEqual(first, second)
        self.assertEqual(first, sorted(first))

    def test_trace_follows_calls_only_and_excludes_non_functions(self) -> None:
        traced = self.analyzer.trace_workflow("entry_a")

        self.assertEqual(self.ids(traced), ["shared", "main", "leaf"])
        self.assertNotIn("isolated", self.ids(traced))

    def test_trace_excludes_non_function_method_results(self) -> None:
        methods_graph = GraphData(
            nodes=[
                function("start"),
                function("class_node", node_type="class"),
                function("method", node_type="method"),
            ],
            edges=[
                relationship("start-class", "start", "class_node"),
                relationship("class-method", "class_node", "method"),
            ],
        )
        analyzer = WorkflowAnalyzer(GraphIndex(methods_graph))

        self.assertEqual(self.ids(analyzer.trace_workflow("start")), ["method"])

    def test_execution_sequence_uses_bfs_order(self) -> None:
        sequence = self.analyzer.get_execution_sequence("entry_a")

        self.assertEqual(
            self.ids(sequence),
            ["entry_a", "shared", "main", "leaf"],
        )

    def test_trace_depth_limits_including_zero(self) -> None:
        self.assertEqual(self.analyzer.trace_workflow("entry_a", max_depth=0), [])
        self.assertEqual(
            self.ids(self.analyzer.trace_workflow("entry_a", max_depth=1)),
            ["shared"],
        )
        self.assertEqual(
            self.ids(self.analyzer.get_execution_sequence("entry_a", max_depth=0)),
            ["entry_a"],
        )

    def test_cycles_and_duplicate_prevention(self) -> None:
        graph = GraphData(
            nodes=[function("a"), function("b"), function("c")],
            edges=[
                relationship("a-b", "a", "b"),
                relationship("b-c", "b", "c"),
                relationship("c-a", "c", "a"),
                relationship("a-c", "a", "c"),
            ],
        )
        analyzer = WorkflowAnalyzer(GraphIndex(graph))

        self.assertEqual(self.ids(analyzer.trace_workflow("a")), ["b", "c"])
        self.assertEqual(self.ids(analyzer.get_execution_sequence("a")), ["a", "b", "c"])

    def test_shared_functions_and_workflow_provenance(self) -> None:
        shared = self.analyzer.find_shared_functions(["entry_b", "entry_a"])

        self.assertEqual(self.ids([item.node for item in shared]), ["leaf", "shared"])
        self.assertEqual(shared[0].workflow_start_ids, ["entry_a", "entry_b"])
        self.assertEqual(shared[1].workflow_start_ids, ["entry_a", "entry_b"])

    def test_workflow_summary_counts_depth_and_terminal_nodes(self) -> None:
        summary = self.analyzer.get_workflow_summary("entry_b")

        self.assertEqual(summary.start_node.id, "entry_b")
        self.assertEqual(summary.reachable_function_count, 2)
        self.assertEqual(summary.reachable_function_ids, ["leaf", "shared"])
        self.assertEqual(self.ids(summary.terminal_reachable_nodes), ["leaf"])
        self.assertEqual(summary.maximum_discovered_depth, 2)
        self.assertFalse(summary.depth_limited)

    def test_terminal_ignores_non_call_edges(self) -> None:
        graph = GraphData(
            nodes=[
                function("start"),
                function("terminal"),
                function("file_node", node_type="file"),
            ],
            edges=[
                relationship("start-terminal", "start", "terminal"),
                relationship("terminal-file", "terminal", "file_node", "IMPORTS"),
            ],
        )
        analyzer = WorkflowAnalyzer(GraphIndex(graph))
        summary = analyzer.get_workflow_summary("start")

        self.assertEqual(summary.reachable_function_ids, ["terminal"])
        self.assertEqual(self.ids(summary.terminal_reachable_nodes), ["terminal"])

    def test_non_function_at_depth_limit_does_not_imply_truncation(self) -> None:
        graph = GraphData(
            nodes=[
                function("start"),
                function("file_node", node_type="file"),
            ],
            edges=[relationship("start-file", "start", "file_node")],
        )
        analyzer = WorkflowAnalyzer(GraphIndex(graph))

        summary = analyzer.get_workflow_summary("start", max_depth=1)

        self.assertEqual(summary.reachable_function_ids, [])
        self.assertFalse(summary.depth_limited)

    def test_depth_limited_summary_is_marked_incomplete(self) -> None:
        summary = self.analyzer.get_workflow_summary("entry_b", max_depth=1)

        self.assertEqual(summary.reachable_function_ids, ["shared"])
        self.assertEqual(summary.maximum_discovered_depth, 1)
        self.assertTrue(summary.depth_limited)

    def test_zero_depth_summary_detects_truncation(self) -> None:
        summary = self.analyzer.get_workflow_summary("entry_b", max_depth=0)

        self.assertEqual(summary.reachable_function_count, 0)
        self.assertEqual(summary.maximum_discovered_depth, 0)
        self.assertTrue(summary.depth_limited)

    def test_unknown_start_ids(self) -> None:
        self.assertEqual(self.analyzer.trace_workflow("unknown"), [])
        self.assertEqual(self.analyzer.get_execution_sequence("unknown"), [])
        summary = self.analyzer.get_workflow_summary("unknown")
        self.assertIsNone(summary.start_node)
        self.assertEqual(summary.reachable_function_ids, [])
        self.assertFalse(summary.depth_limited)

    def test_invalid_max_depth_values(self) -> None:
        for max_depth in (-1, True, 1.5, "2"):
            with self.subTest(max_depth=max_depth):
                with self.assertRaisesRegex(ValueError, "max_depth"):
                    self.analyzer.trace_workflow("entry_a", max_depth=max_depth)
                with self.assertRaisesRegex(ValueError, "max_depth"):
                    self.analyzer.get_execution_sequence("entry_a", max_depth=max_depth)
                with self.assertRaisesRegex(ValueError, "max_depth"):
                    self.analyzer.get_workflow_summary("entry_a", max_depth=max_depth)
                with self.assertRaisesRegex(ValueError, "max_depth"):
                    self.analyzer.get_workflow_summary("unknown", max_depth=max_depth)

    def test_empty_graph_and_disconnected_nodes(self) -> None:
        empty = WorkflowAnalyzer(GraphIndex(GraphData(nodes=[], edges=[])))
        self.assertEqual(empty.discover_entry_points(), [])
        self.assertEqual(empty.trace_workflow("missing"), [])
        self.assertEqual(empty.find_shared_functions([]), [])

        summary = self.analyzer.get_workflow_summary("isolated")
        self.assertEqual(summary.reachable_function_ids, [])
        self.assertEqual(summary.terminal_reachable_nodes, [])
        self.assertFalse(summary.depth_limited)


if __name__ == "__main__":
    unittest.main()
