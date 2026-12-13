import sys
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.graph_engine import GraphIndex
from app.models.schemas import GraphData, GraphEdge, GraphNode


def make_node(
    node_id: str,
    name: str,
    node_type: str,
    file_path: str,
    **kwargs,
) -> GraphNode:
    return GraphNode(
        id=node_id,
        name=name,
        type=node_type,
        file_path=file_path,
        label=kwargs.pop("label", name),
        **kwargs,
    )


def make_edge(
    edge_id: str,
    source: str,
    target: str,
    edge_type: str,
    **kwargs,
) -> GraphEdge:
    return GraphEdge(
        id=edge_id,
        source=source,
        target=target,
        type=edge_type,
        **kwargs,
    )


class GraphIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.file_a = make_node("file:a.py", "a.py", "file", "src/a.py")
        self.function_a = make_node(
            "func:a.py::run",
            "run",
            "function",
            "src/a.py",
            signature="def run()",
        )
        self.function_duplicate = make_node(
            "func:b.py::run",
            "run",
            "function",
            "src/b.py",
            language="Python",
        )
        self.class_a = make_node(
            "class:a.py::Payment",
            "Payment",
            "class",
            "src/a.py",
        )

        self.import_edge = make_edge(
            "file:a.py--IMPORTS-->file:b.py",
            self.file_a.id,
            self.function_duplicate.id,
            "IMPORTS",
        )
        self.call_edge = make_edge(
            "func:a.py::run--CALLS-->func:b.py::run",
            self.function_a.id,
            self.function_duplicate.id,
            "CALLS",
            line=12,
        )
        self.contains_edge = make_edge(
            "file:a.py--CONTAINS-->func:a.py::run",
            self.file_a.id,
            self.function_a.id,
            "CONTAINS",
        )

        self.graph = GraphData(
            nodes=[
                self.file_a,
                self.function_a,
                self.function_duplicate,
                self.class_a,
            ],
            edges=[
                self.import_edge,
                self.call_edge,
                self.contains_edge,
            ],
        )
        self.index = GraphIndex(self.graph)

    def test_index_construction_and_lookup_by_id(self) -> None:
        self.assertIs(self.index.get_node(self.function_a.id), self.function_a)
        self.assertIsNone(self.index.get_node("missing"))
        self.assertEqual(len(self.index.nodes_by_id), 4)

    def test_lookup_by_name_preserves_duplicate_symbols(self) -> None:
        matches = self.index.get_nodes_by_name("run")

        self.assertEqual(len(matches), 2)
        self.assertIs(matches[0], self.function_a)
        self.assertIs(matches[1], self.function_duplicate)

    def test_lookup_by_type_and_file(self) -> None:
        functions = self.index.get_nodes_by_type("function")
        file_nodes = self.index.get_nodes_by_file("src/a.py")

        self.assertEqual(functions, [self.function_a, self.function_duplicate])
        self.assertEqual(file_nodes, [self.file_a, self.function_a, self.class_a])
        self.assertEqual(self.index.get_nodes_by_type("module"), [])
        self.assertEqual(self.index.get_nodes_by_file("missing.py"), [])

    def test_incoming_and_outgoing_edges(self) -> None:
        outgoing = self.index.get_outgoing_edges(self.function_a.id)
        incoming = self.index.get_incoming_edges(self.function_duplicate.id)

        self.assertEqual(outgoing, [self.call_edge])
        self.assertEqual(incoming, [self.import_edge, self.call_edge])
        self.assertEqual(
            self.index.get_edges_between(self.function_a.id, self.function_duplicate.id),
            [self.call_edge],
        )

    def test_edge_type_filtering(self) -> None:
        self.assertEqual(
            self.index.get_edges_by_type("CALLS"),
            [self.call_edge],
        )
        self.assertEqual(
            self.index.get_edges_by_type("CONTAINS"),
            [self.contains_edge],
        )
        self.assertEqual(self.index.get_edges_by_type("INHERITS"), [])

    def test_empty_graph_handling(self) -> None:
        index = GraphIndex(GraphData(nodes=[], edges=[]))

        self.assertIsNone(index.get_node("missing"))
        self.assertEqual(index.get_nodes_by_name("missing"), [])
        self.assertEqual(index.get_nodes_by_type("function"), [])
        self.assertEqual(index.get_nodes_by_file("missing.py"), [])
        self.assertEqual(index.get_outgoing_edges("missing"), [])
        self.assertEqual(index.get_incoming_edges("missing"), [])
        self.assertEqual(index.get_edges_by_type("CALLS"), [])

    def test_missing_optional_fields_are_safe(self) -> None:
        node = GraphNode(
            id="node:minimal",
            type="function",
            name="minimal",
            label="minimal",
            file_path="src/minimal.py",
        )
        edge = GraphEdge(
            id="edge:minimal",
            source=node.id,
            target=node.id,
            type="CALLS",
        )
        graph = GraphData(nodes=[node], edges=[edge])

        index = GraphIndex(graph)

        self.assertIs(index.get_node(node.id), node)
        self.assertIs(index.get_outgoing_edges(node.id)[0], edge)
        self.assertIsNone(node.language)
        self.assertIsNone(node.signature)
        self.assertIsNone(node.docstring)
        self.assertIsNone(edge.line)
        self.assertIsNone(edge.label)

    def test_original_graph_objects_are_preserved_and_not_mutated(self) -> None:
        original_node_ids = [node.id for node in self.graph.nodes]
        original_edge_ids = [edge.id for edge in self.graph.edges]

        lookup = self.index.get_nodes_by_name("run")
        lookup.clear()

        self.assertEqual([node.id for node in self.graph.nodes], original_node_ids)
        self.assertEqual([edge.id for edge in self.graph.edges], original_edge_ids)
        self.assertIs(self.index.get_node(self.function_a.id), self.function_a)

    def test_duplicate_node_ids_are_rejected(self) -> None:
        duplicate = make_node("duplicate", "duplicate", "function", "src/duplicate.py")
        graph = GraphData(
            nodes=[
                duplicate,
                make_node("duplicate", "other", "function", "src/other.py"),
            ],
            edges=[],
        )

        with self.assertRaisesRegex(ValueError, "Duplicate graph node ID"):
            GraphIndex(graph)

    def test_empty_node_id_is_rejected(self) -> None:
        graph = GraphData(
            nodes=[make_node("", "empty", "function", "src/empty.py")],
            edges=[],
        )

        with self.assertRaisesRegex(ValueError, "Invalid graph node ID"):
            GraphIndex(graph)

    def test_whitespace_only_node_id_is_rejected(self) -> None:
        graph = GraphData(
            nodes=[make_node("   ", "whitespace", "function", "src/whitespace.py")],
            edges=[],
        )

        with self.assertRaisesRegex(ValueError, "Invalid graph node ID"):
            GraphIndex(graph)


if __name__ == "__main__":
    unittest.main()
