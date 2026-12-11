from collections import defaultdict
from typing import Dict, Iterable, List, Optional

from app.models.schemas import GraphData, GraphEdge, GraphNode


class GraphIndex:
    """Build reusable in-memory indexes for an existing GraphData object.

    The GraphIndex retains the original GraphNode and GraphEdge instances. It
    creates independent lookup containers, but it never changes or rewrites
    the source GraphData.
    """

    def __init__(self, graph: GraphData) -> None:
        self.nodes_by_id: Dict[str, GraphNode] = {}
        self.nodes_by_name: Dict[str, List[GraphNode]] = defaultdict(list)
        self.nodes_by_type: Dict[str, List[GraphNode]] = defaultdict(list)
        self.nodes_by_file: Dict[str, List[GraphNode]] = defaultdict(list)
        self.outgoing_edges: Dict[str, List[GraphEdge]] = defaultdict(list)
        self.incoming_edges: Dict[str, List[GraphEdge]] = defaultdict(list)
        self.edges_by_type: Dict[str, List[GraphEdge]] = defaultdict(list)

        self._index_nodes(graph.nodes)
        self._index_edges(graph.edges)

    def _index_nodes(self, nodes: Iterable[GraphNode]) -> None:
        for node in nodes:
            node_id = getattr(node, "id", None)
            if not isinstance(node_id, str) or not node_id.strip():
                raise ValueError("Invalid graph node ID: node IDs must be non-empty strings.")
            if node_id in self.nodes_by_id:
                raise ValueError(f"Duplicate graph node ID: {node_id}")
            self.nodes_by_id[node_id] = node

            name = getattr(node, "name", None)
            if name:
                self.nodes_by_name[name].append(node)

            node_type = getattr(node, "type", None)
            if node_type:
                self.nodes_by_type[node_type].append(node)

            file_path = getattr(node, "file_path", None)
            if file_path:
                self.nodes_by_file[file_path].append(node)

    def _index_edges(self, edges: Iterable[GraphEdge]) -> None:
        for edge in edges:
            source = getattr(edge, "source", None)
            target = getattr(edge, "target", None)
            edge_type = getattr(edge, "type", None)

            if source:
                self.outgoing_edges[source].append(edge)
            if target:
                self.incoming_edges[target].append(edge)
            if edge_type:
                self.edges_by_type[edge_type].append(edge)

    def get_node(self, node_id: str) -> Optional[GraphNode]:
        """Return a node by ID, or None when it is not indexed."""
        return self.nodes_by_id.get(node_id)

    def get_nodes_by_name(self, name: str) -> List[GraphNode]:
        """Return all nodes with the exact name."""
        return list(self.nodes_by_name.get(name, []))

    def get_nodes_by_type(self, node_type: str) -> List[GraphNode]:
        """Return all nodes of the requested type."""
        return list(self.nodes_by_type.get(node_type, []))

    def get_nodes_by_file(self, file_path: str) -> List[GraphNode]:
        """Return all nodes associated with an exact source file path."""
        return list(self.nodes_by_file.get(file_path, []))

    def get_outgoing_edges(self, node_id: str) -> List[GraphEdge]:
        """Return edges whose source is the requested node ID."""
        return list(self.outgoing_edges.get(node_id, []))

    def get_incoming_edges(self, node_id: str) -> List[GraphEdge]:
        """Return edges whose target is the requested node ID."""
        return list(self.incoming_edges.get(node_id, []))

    def get_edges_by_type(self, edge_type: str) -> List[GraphEdge]:
        """Return all edges of the requested relationship type."""
        return list(self.edges_by_type.get(edge_type, []))

    def get_edges_between(self, source_id: str, target_id: str) -> List[GraphEdge]:
        """Return edges that connect one source node directly to one target node."""
        return [
            edge
            for edge in self.outgoing_edges.get(source_id, [])
            if getattr(edge, "target", None) == target_id
        ]
