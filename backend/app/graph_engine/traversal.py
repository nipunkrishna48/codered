from collections import deque
from typing import Iterable, List, Optional, Set

from app.graph_engine.indexes import GraphIndex
from app.models.schemas import GraphEdge, GraphNode


class GraphTraversalEngine:
    """Reusable directed graph traversal over an existing GraphIndex."""

    def __init__(self, graph_index: GraphIndex) -> None:
        self.graph_index = graph_index

    @staticmethod
    def _validate_max_depth(max_depth: Optional[int]) -> None:
        if max_depth is not None:
            if isinstance(max_depth, bool) or not isinstance(max_depth, int):
                raise ValueError("max_depth must be a non-negative integer or None")
            if max_depth < 0:
                raise ValueError("max_depth cannot be negative")

    @staticmethod
    def _edge_type_set(edge_types: Optional[Iterable[str]]) -> Optional[Set[str]]:
        """Normalize filters; reject non-iterables and non-string members."""
        if edge_types is None:
            return None
        if isinstance(edge_types, str):
            return {edge_types}
        try:
            values = list(edge_types)
        except TypeError as exc:
            raise ValueError("edge_types must be a string or an iterable of strings") from exc
        if any(not isinstance(edge_type, str) for edge_type in values):
            raise ValueError("edge_types must contain only strings")
        return set(values)

    @staticmethod
    def _edge_matches(edge: GraphEdge, edge_type_set: Optional[Set[str]]) -> bool:
        return edge_type_set is None or edge.type in edge_type_set

    def _sorted_neighbor_ids(
        self,
        node_id: str,
        incoming: bool,
        edge_type_set: Optional[Set[str]],
    ) -> List[str]:
        edges = (
            self.graph_index.get_incoming_edges(node_id)
            if incoming
            else self.graph_index.get_outgoing_edges(node_id)
        )
        neighbor_ids = {
            edge.source if incoming else edge.target
            for edge in edges
            if self._edge_matches(edge, edge_type_set)
        }
        neighbor_ids.discard(node_id)
        return sorted(
            neighbor_id
            for neighbor_id in neighbor_ids
            if neighbor_id in self.graph_index.nodes_by_id
        )

    def downstream(
        self,
        start_node_id: str,
        max_depth: Optional[int] = None,
        edge_types: Optional[Iterable[str]] = None,
    ) -> List[GraphNode]:
        """Return reachable nodes by following outgoing edges in BFS order.

        Unknown start IDs return an empty list. ``edge_types`` accepts one
        string or an iterable of strings; invalid values raise ``ValueError``.
        """
        self._validate_max_depth(max_depth)
        edge_type_set = self._edge_type_set(edge_types)
        if self.graph_index.get_node(start_node_id) is None:
            return []
        if max_depth == 0:
            return []

        visited = {start_node_id}
        queue = deque([(start_node_id, 0)])
        reachable: List[GraphNode] = []

        while queue:
            current_id, depth = queue.popleft()
            if max_depth is not None and depth >= max_depth:
                continue

            for neighbor_id in self._sorted_neighbor_ids(
                current_id,
                incoming=False,
                edge_type_set=edge_type_set,
            ):
                if neighbor_id in visited:
                    continue
                visited.add(neighbor_id)
                neighbor = self.graph_index.get_node(neighbor_id)
                if neighbor is not None:
                    reachable.append(neighbor)
                    queue.append((neighbor_id, depth + 1))

        return reachable

    def upstream(
        self,
        start_node_id: str,
        max_depth: Optional[int] = None,
        edge_types: Optional[Iterable[str]] = None,
    ) -> List[GraphNode]:
        """Return reachable nodes by following incoming edges in BFS order.

        Unknown start IDs return an empty list. ``edge_types`` accepts one
        string or an iterable of strings; invalid values raise ``ValueError``.
        """
        self._validate_max_depth(max_depth)
        edge_type_set = self._edge_type_set(edge_types)
        if self.graph_index.get_node(start_node_id) is None:
            return []
        if max_depth == 0:
            return []

        visited = {start_node_id}
        queue = deque([(start_node_id, 0)])
        reachable: List[GraphNode] = []

        while queue:
            current_id, depth = queue.popleft()
            if max_depth is not None and depth >= max_depth:
                continue

            for neighbor_id in self._sorted_neighbor_ids(
                current_id,
                incoming=True,
                edge_type_set=edge_type_set,
            ):
                if neighbor_id in visited:
                    continue
                visited.add(neighbor_id)
                neighbor = self.graph_index.get_node(neighbor_id)
                if neighbor is not None:
                    reachable.append(neighbor)
                    queue.append((neighbor_id, depth + 1))

        return reachable

    def shortest_path(
        self,
        source_id: str,
        target_id: str,
        edge_types: Optional[Iterable[str]] = None,
    ) -> List[str]:
        """Return a shortest directed node-ID path, or an empty list.

        Unknown IDs return an empty path. ``edge_types`` accepts one string or
        an iterable of strings; invalid values raise ``ValueError``.
        """
        edge_type_set = self._edge_type_set(edge_types)
        source = self.graph_index.get_node(source_id)
        target = self.graph_index.get_node(target_id)
        if source is None or target is None:
            return []
        if source_id == target_id:
            return [source_id]

        queue = deque([source_id])
        parent = {source_id: None}

        while queue:
            current_id = queue.popleft()
            for neighbor_id in self._sorted_neighbor_ids(
                current_id,
                incoming=False,
                edge_type_set=edge_type_set,
            ):
                if neighbor_id in parent:
                    continue
                parent[neighbor_id] = current_id
                if neighbor_id == target_id:
                    path = [target_id]
                    current = target_id
                    while parent[current] is not None:
                        current = parent[current]
                        path.append(current)
                    path.reverse()
                    return path
                queue.append(neighbor_id)

        return []

    def get_neighbors(
        self,
        node_id: str,
        direction: str = "both",
        edge_types: Optional[Iterable[str]] = None,
    ) -> List[GraphNode]:
        """Return unique neighbors in the requested direction.

        Unknown node IDs return an empty list. ``edge_types`` accepts one string
        or an iterable of strings; invalid values raise ``ValueError``.
        """
        if direction not in {"incoming", "outgoing", "both"}:
            raise ValueError(
                "direction must be 'incoming', 'outgoing', or 'both'"
            )
        edge_type_set = self._edge_type_set(edge_types)
        if self.graph_index.get_node(node_id) is None:
            return []

        neighbor_ids: Set[str] = set()
        if direction in {"incoming", "both"}:
            neighbor_ids.update(
                self._sorted_neighbor_ids(
                    node_id,
                    incoming=True,
                    edge_type_set=edge_type_set,
                )
            )
        if direction in {"outgoing", "both"}:
            neighbor_ids.update(
                self._sorted_neighbor_ids(
                    node_id,
                    incoming=False,
                    edge_type_set=edge_type_set,
                )
            )
        neighbor_ids.discard(node_id)

        return [
            neighbor
            for neighbor_id in sorted(neighbor_ids)
            if (neighbor := self.graph_index.get_node(neighbor_id)) is not None
        ]
