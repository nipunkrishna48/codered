from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Set

from app.graph_engine.indexes import GraphIndex
from app.graph_engine.traversal import GraphTraversalEngine
from app.models.schemas import GraphNode


_EXECUTABLE_NODE_TYPES = {"function", "method"}


@dataclass(frozen=True)
class SharedFunction:
    """A function or method reachable from multiple workflow starts."""

    node: GraphNode
    workflow_start_ids: List[str]


@dataclass(frozen=True)
class WorkflowSummary:
    """Static graph-derived summary of one workflow."""

    start_node: Optional[GraphNode]
    reachable_function_count: int
    reachable_function_ids: List[str]
    terminal_reachable_nodes: List[GraphNode]
    maximum_discovered_depth: int
    depth_limited: bool


class WorkflowAnalyzer:
    """Analyze static call workflows using an existing GraphIndex.

    Workflow order is a deterministic breadth-first approximation based on
    indexed CALLS edges. It is not a guarantee of runtime execution order.
    """

    def __init__(self, graph_index: GraphIndex) -> None:
        self.graph_index = graph_index
        self.traversal = GraphTraversalEngine(graph_index)

    @staticmethod
    def _is_executable_node(node: Optional[GraphNode]) -> bool:
        return node is not None and node.type in _EXECUTABLE_NODE_TYPES

    def _outgoing_call_targets(self, node_id: str) -> Set[str]:
        targets = {
            edge.target
            for edge in self.graph_index.get_outgoing_edges(node_id)
            if edge.type == "CALLS"
            and edge.target in self.graph_index.nodes_by_id
            and self._is_executable_node(self.graph_index.get_node(edge.target))
        }
        targets.discard(node_id)
        return targets

    def discover_entry_points(self) -> List[GraphNode]:
        """Return explicit entry points and uncalled functions that call others.

        The existing analyzer sets ``metrics.is_entry_point`` for ``main``
        functions and selected route-decorated functions. Otherwise, a
        function/method must have no incoming CALLS edge and at least one
        outgoing CALLS edge to an indexed function/method. This intentionally
        excludes disconnected leaf functions, which are not evidence of an
        application entry point.
        """
        candidates: List[GraphNode] = []
        for node in self.graph_index.get_nodes_by_type("function"):
            candidates.append(node)
        for node in self.graph_index.get_nodes_by_type("method"):
            candidates.append(node)

        entry_points: List[GraphNode] = []
        for node in candidates:
            incoming_calls = [
                edge
                for edge in self.graph_index.get_incoming_edges(node.id)
                if edge.type == "CALLS"
            ]
            explicit_entry = bool(node.metrics.is_entry_point)
            uncalled_orchestrator = (
                not incoming_calls and bool(self._outgoing_call_targets(node.id))
            )
            if explicit_entry or uncalled_orchestrator:
                entry_points.append(node)

        return sorted(entry_points, key=lambda node: node.id)

    def trace_workflow(
        self,
        start_node_id: str,
        max_depth: Optional[int] = None,
    ) -> List[GraphNode]:
        """Return reachable function/method nodes, excluding the start node."""
        reachable = self.traversal.downstream(
            start_node_id,
            max_depth=max_depth,
            edge_types=["CALLS"],
        )
        start_node = self.graph_index.get_node(start_node_id)
        if not self._is_executable_node(start_node):
            return []
        return [node for node in reachable if self._is_executable_node(node)]

    def get_execution_sequence(
        self,
        start_node_id: str,
        max_depth: Optional[int] = None,
    ) -> List[GraphNode]:
        """Return start plus reachable functions in static BFS order.

        The sequence is a static graph-derived approximation, not guaranteed
        runtime execution order.
        """
        reachable = self.trace_workflow(start_node_id, max_depth=max_depth)
        start_node = self.graph_index.get_node(start_node_id)
        if not self._is_executable_node(start_node):
            return []
        return [start_node, *reachable]

    def find_shared_functions(
        self,
        start_node_ids: Iterable[str],
    ) -> List[SharedFunction]:
        """Find functions/methods reached from more than one distinct start."""
        provenance: Dict[str, Set[str]] = {}
        for start_node_id in sorted(set(start_node_ids)):
            for node in self.trace_workflow(start_node_id):
                provenance.setdefault(node.id, set()).add(start_node_id)

        shared: List[SharedFunction] = []
        for node_id in sorted(provenance):
            workflow_ids = sorted(provenance[node_id])
            if len(workflow_ids) > 1:
                node = self.graph_index.get_node(node_id)
                if node is not None:
                    shared.append(
                        SharedFunction(node=node, workflow_start_ids=workflow_ids)
                    )
        return shared

    def get_workflow_summary(
        self,
        start_node_id: str,
        max_depth: Optional[int] = None,
    ) -> WorkflowSummary:
        """Summarize reachable calls and whether a depth limit truncates them.

        Depths are shortest CALLS-edge distances from the start. Truncation is
        determined by comparing the traversal engine's bounded and unbounded
        reachable sets, rather than by reimplementing graph traversal.
        """
        bounded_graph_nodes = self.traversal.downstream(
            start_node_id,
            max_depth=max_depth,
            edge_types=["CALLS"],
        )
        start_node = self.graph_index.get_node(start_node_id)
        if not self._is_executable_node(start_node):
            return WorkflowSummary(
                start_node=start_node,
                reachable_function_count=0,
                reachable_function_ids=[],
                terminal_reachable_nodes=[],
                maximum_discovered_depth=0,
                depth_limited=False,
            )

        bounded_graph_ids = {node.id for node in bounded_graph_nodes}
        reachable_ids = sorted(
            node.id
            for node in bounded_graph_nodes
            if self._is_executable_node(node)
        )
        reachable_nodes = [
            node
            for node_id in reachable_ids
            if (node := self.graph_index.get_node(node_id)) is not None
        ]

        terminal_nodes = [
            node
            for node in reachable_nodes
            if not self._outgoing_call_targets(node.id)
        ]
        maximum_depth = max(
            (
                len(
                    self.traversal.shortest_path(
                        start_node_id,
                        node.id,
                        edge_types=["CALLS"],
                    )
                )
                - 1
                for node in reachable_nodes
            ),
            default=0,
        )

        depth_limited = False
        if max_depth is not None:
            unbounded_nodes = self.traversal.downstream(
                start_node_id,
                edge_types=["CALLS"],
            )
            depth_limited = any(
                node.id not in bounded_graph_ids for node in unbounded_nodes
            )

        return WorkflowSummary(
            start_node=start_node,
            reachable_function_count=len(reachable_nodes),
            reachable_function_ids=reachable_ids,
            terminal_reachable_nodes=terminal_nodes,
            maximum_discovered_depth=maximum_depth,
            depth_limited=depth_limited,
        )
