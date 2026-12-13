import sys
import unittest
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.graph_engine.indexes import GraphIndex
from app.graph_engine.search import SymbolSearchEngine
from app.models.schemas import GraphData, GraphNode


def make_node(
    node_id: str,
    name: str,
    node_type: str,
    file_path: str,
    label: str | None = None,
) -> GraphNode:
    return GraphNode(
        id=node_id,
        name=name,
        type=node_type,
        label=label if label is not None else name,
        file_path=file_path,
    )


class SymbolSearchEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        nodes = [
            make_node("func:a.py::run", "run", "function", "src/a.py"),
            make_node("func:b.py::run", "run", "function", "src/b.py"),
            make_node("func:a.py::runner", "runner", "function", "src/a.py"),
            make_node("method:a.py::Payment.run", "Payment.run", "method", "src/a.py"),
            make_node("class:a.py::Payment", "Payment", "class", "src/a.py"),
            make_node("func:a.py::processPayment", "processPayment", "function", "src/a.py"),
            make_node("func:c.py::renderer", "renderer", "function", "src/c.py"),
            make_node("file:a.py", "a.py", "file", "src/a.py"),
        ]
        self.graph = GraphData(nodes=nodes, edges=[])
        self.index = GraphIndex(self.graph)
        self.engine = SymbolSearchEngine(self.index)

    def test_exact_matching(self) -> None:
        results = self.engine.search("run")

        exact = [result for result in results if result.match_type == "exact"]
        self.assertEqual(len(exact), 2)
        self.assertTrue(all(result.node.name == "run" for result in exact))

    def test_case_insensitive_exact_matching(self) -> None:
        results = self.engine.search("payment")

        exact_case_insensitive = [
            result for result in results
            if result.match_type == "case_insensitive_exact"
        ]
        self.assertEqual(len(exact_case_insensitive), 1)
        self.assertEqual(exact_case_insensitive[0].node.name, "Payment")

    def test_prefix_matching(self) -> None:
        results = self.engine.search("run")

        prefixes = [result.node.name for result in results if result.match_type == "prefix"]
        self.assertIn("runner", prefixes)

    def test_substring_matching(self) -> None:
        results = self.engine.search("ment")

        substrings = [
            result.node.name for result in results
            if result.match_type == "substring"
        ]
        self.assertIn("Payment", substrings)
        self.assertIn("Payment.run", substrings)

    def test_fuzzy_matching(self) -> None:
        results = self.engine.search("paymnt")

        fuzzy = [result for result in results if result.match_type == "fuzzy"]
        names = {result.node.name for result in fuzzy}
        self.assertIn("Payment", names)

    def test_ranking_order_is_deterministic(self) -> None:
        results = self.engine.search("run")
        categories = [result.match_type for result in results]

        category_positions = [
            categories.index(match_type)
            for match_type in ("exact", "prefix", "substring", "fuzzy")
            if match_type in categories
        ]
        self.assertEqual(category_positions, sorted(category_positions))

        exact_results = [result for result in results if result.match_type == "exact"]
        self.assertEqual(
            [result.node.id for result in exact_results],
            ["func:a.py::run", "func:b.py::run"],
        )

    def test_symbol_type_filtering(self) -> None:
        results = self.engine.search("Payment", symbol_type="class")

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].node.type, "class")

    def test_file_path_filtering(self) -> None:
        results = self.engine.search("run", file_path="src/a.py")

        self.assertTrue(results)
        self.assertTrue(all(result.node.file_path == "src/a.py" for result in results))

    def test_combined_filtering(self) -> None:
        results = self.engine.search(
            "run",
            symbol_type="function",
            file_path="src/b.py",
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].node.id, "func:b.py::run")

    def test_empty_queries_return_no_results(self) -> None:
        self.assertEqual(self.engine.search(""), [])
        self.assertEqual(self.engine.search("   "), [])

    def test_no_result_query(self) -> None:
        self.assertEqual(self.engine.search("completely_unrelated_xyz"), [])

    def test_result_limits(self) -> None:
        self.assertEqual(len(self.engine.search("run", limit=1)), 1)
        self.assertEqual(self.engine.search("run", limit=0), [])
        self.assertEqual(self.engine.search("run", limit=-4), [])

    def test_duplicate_symbol_names_are_preserved(self) -> None:
        results = self.engine.search("run")
        exact_duplicates = [
            result for result in results
            if result.match_type == "exact" and result.node.name == "run"
        ]

        self.assertEqual(
            {result.node.id for result in exact_duplicates},
            {"func:a.py::run", "func:b.py::run"},
        )


if __name__ == "__main__":
    unittest.main()
