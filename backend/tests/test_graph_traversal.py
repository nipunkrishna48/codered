import sys
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.graph_engine.indexes import GraphIndex
from app.graph_engine.traversal import GraphTraversalEngine
from app.models.schemas import GraphData, GraphEdge, GraphNode


def node(node_id: str, name: str = None) -> GraphNode:
    return GraphNode(
        id=node_id,
        type="function",
        name=name if name is not None else node_id,
        label=name if name is not None else node_id,
        file_path=f"src/{node_id}.py",
    )


def edge(edge_id: str, source: str, target: str, edge_type: str) -> GraphEdge:
    return GraphEdge(
        id=edge_id,
        source=source,
        target=target,
        type=edge_type,
    )


class GraphTraversalEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        nodes = [
            node("a"),
            node("b"),
            node("c"),
            node("d"),
            node("e"),
            node("x"),
        ]
        edges = [
            edge("a-b", "a", "b", "CALLS"),
            edge("a-c", "a", "c", "CALLS"),
            edge("b-d", "b", "d", "CALLS"),
            edge("c-d", "c", "d", "DEPENDS_ON"),
            edge("d-e", "d", "e", "CALLS"),
            edge("e-b", "e", "b", "CALLS"),
        ]
        graph = GraphData(nodes=nodes, edges=edges)
        self.index = GraphIndex(graph)
        self.traversal = GraphTraversalEngine(self.index)

    def node_ids(self, nodes):
        return [item.id for item in nodes]

    def test_basic_downstream_traversal(self) -> None:
        result = self.traversal.downstream("a")

        self.assertEqual(self.node_ids(result), ["b", "c", "d", "e"])

    def test_basic_upstream_traversal(self) -> None:
        result = self.traversal.upstream("d")

        self.assertEqual(self.node_ids(result), ["b", "c", "a", "e"])

    def test_max_depth_boundaries(self) -> None:
        self.assertEqual(self.traversal.downstream("a", max_depth=0), [])
        self.assertEqual(
            self.node_ids(self.traversal.downstream("a", max_depth=1)),
            ["b", "c"],
        )
        self.assertEqual(
            self.node_ids(self.traversal.downstream("a", max_depth=2)),
            ["b", "c", "d"],
        )
        self.assertEqual(
            self.node_ids(self.traversal.upstream("d", max_depth=1)),
            ["b", "c"],
        )

    def test_edge_type_filtering(self) -> None:
        self.assertEqual(
            self.node_ids(
                self.traversal.downstream("c", edge_types=["DEPENDS_ON"])
            ),
            ["d"],
        )
        self.assertEqual(
            self.node_ids(
                self.traversal.upstream("d", edge_types=["CALLS"])
            ),
            ["b", "a", "e"],
        )

    def test_multiple_edge_types_are_traversed_together(self) -> None:
        edge_types = ["CALLS", "DEPENDS_ON"]

        self.assertEqual(
            self.node_ids(self.traversal.downstream("a", edge_types=edge_types)),
            ["b", "c", "d", "e"],
        )
        self.assertEqual(
            self.traversal.shortest_path("a", "e", edge_types=edge_types),
            ["a", "b", "d", "e"],
        )
        self.assertEqual(
            self.node_ids(self.traversal.upstream("d", edge_types=edge_types)),
            ["b", "c", "a", "e"],
        )

    def test_shortest_path_found(self) -> None:
        self.assertEqual(
            self.traversal.shortest_path("a", "e"),
            ["a", "b", "d", "e"],
        )

    def test_no_path_found(self) -> None:
        self.assertEqual(self.traversal.shortest_path("a", "x"), [])

    def test_source_equals_target(self) -> None:
        self.assertEqual(self.traversal.shortest_path("a", "a"), ["a"])
        self.assertEqual(self.traversal.shortest_path("unknown", "unknown"), [])

    def test_deterministic_choice_between_shortest_paths(self) -> None:
        graph = GraphData(
            nodes=[node("a"), node("b"), node("c"), node("d")],
            edges=[
                edge("a-c", "a", "c", "CALLS"),
                edge("a-b", "a", "b", "CALLS"),
                edge("c-d", "c", "d", "CALLS"),
                edge("b-d", "b", "d", "CALLS"),
            ],
        )
        traversal = GraphTraversalEngine(GraphIndex(graph))

        self.assertEqual(
            traversal.shortest_path("a", "d"),
            ["a", "b", "d"],
        )

    def test_cyclic_graph_handling(self) -> None:
        result = self.traversal.downstream("b")

        self.assertEqual(self.node_ids(result), ["d", "e"])

    def test_unknown_node_ids(self) -> None:
        self.assertEqual(self.traversal.downstream("unknown"), [])
        self.assertEqual(self.traversal.upstream("unknown"), [])
        self.assertEqual(self.traversal.shortest_path("a", "unknown"), [])
        self.assertEqual(
            self.traversal.get_neighbors("unknown"),
            [],
        )

    def test_invalid_direction(self) -> None:
        with self.assertRaisesRegex(ValueError, "direction"):
            self.traversal.get_neighbors("a", direction="sideways")

    def test_negative_max_depth(self) -> None:
        with self.assertRaisesRegex(ValueError, "max_depth"):
            self.traversal.downstream("a", max_depth=-1)
        with self.assertRaisesRegex(ValueError, "max_depth"):
            self.traversal.upstream("a", max_depth=-1)

    def test_invalid_max_depth_types(self) -> None:
        for invalid_depth in (True, 1.5, "2"):
            with self.subTest(max_depth=invalid_depth):
                with self.assertRaisesRegex(ValueError, "max_depth"):
                    self.traversal.downstream("a", max_depth=invalid_depth)
                with self.assertRaisesRegex(ValueError, "max_depth"):
                    self.traversal.upstream("a", max_depth=invalid_depth)

    def test_self_loop_is_not_returned_as_a_neighbor_or_traversal_result(self) -> None:
        graph = GraphData(
            nodes=[node("self")],
            edges=[edge("self-loop", "self", "self", "CALLS")],
        )
        traversal = GraphTraversalEngine(GraphIndex(graph))

        self.assertEqual(traversal.downstream("self"), [])
        self.assertEqual(traversal.upstream("self"), [])
        self.assertEqual(traversal.get_neighbors("self"), [])
        self.assertEqual(traversal.get_neighbors("self", "incoming"), [])
        self.assertEqual(traversal.get_neighbors("self", "outgoing"), [])

    def test_invalid_edge_type_filters_are_consistent(self) -> None:
        invalid_filters = (1, ["CALLS", 2])
        for edge_types in invalid_filters:
            for node_id in ("a", "unknown"):
                with self.subTest(edge_types=edge_types, node_id=node_id):
                    with self.assertRaisesRegex(ValueError, "edge_types"):
                        self.traversal.downstream(node_id, edge_types=edge_types)
                    with self.assertRaisesRegex(ValueError, "edge_types"):
                        self.traversal.upstream(node_id, edge_types=edge_types)
                    with self.assertRaisesRegex(ValueError, "edge_types"):
                        self.traversal.shortest_path(
                            node_id,
                            "b" if node_id == "a" else "unknown",
                            edge_types=edge_types,
                        )
                    with self.assertRaisesRegex(ValueError, "edge_types"):
                        self.traversal.get_neighbors(node_id, edge_types=edge_types)

    def test_neighbor_lookup_in_all_directions(self) -> None:
        self.assertEqual(
            self.node_ids(self.traversal.get_neighbors("d", "incoming")),
            ["b", "c"],
        )
        self.assertEqual(
            self.node_ids(self.traversal.get_neighbors("d", "outgoing")),
            ["e"],
        )
        self.assertEqual(
            self.node_ids(self.traversal.get_neighbors("d", "both")),
            ["b", "c", "e"],
        )

    def test_neighbor_edge_type_filter(self) -> None:
        self.assertEqual(
            self.node_ids(
                self.traversal.get_neighbors("d", "both", ["CALLS"])
            ),
            ["b", "e"],
        )

    def test_disconnected_node(self) -> None:
        self.assertEqual(self.traversal.downstream("x"), [])
        self.assertEqual(self.traversal.upstream("x"), [])
        self.assertEqual(self.traversal.get_neighbors("x"), [])

    def test_empty_graph(self) -> None:
        traversal = GraphTraversalEngine(
            GraphIndex(GraphData(nodes=[], edges=[]))
        )

        self.assertEqual(traversal.downstream("a"), [])
        self.assertEqual(traversal.upstream("a"), [])
        self.assertEqual(traversal.shortest_path("a", "a"), [])
        self.assertEqual(traversal.get_neighbors("a"), [])


if __name__ == "__main__":
    unittest.main()
