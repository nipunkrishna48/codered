from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Set, Tuple

from app.graph_engine.indexes import GraphIndex
from app.graph_engine.traversal import GraphTraversalEngine
from app.models.schemas import GraphNode


DEFAULT_IMPACT_RELATIONSHIPS = (
    "CALLS",
    "IMPORTS",
    "DEPENDS_ON",
    "INHERITS",
)


@dataclass(frozen=True)
class ImpactPath:
    """One affected node and its deterministic explanation path."""

    affected_node: GraphNode
    distance: int
    path_node_ids: List[str]
    relationship_types: List[str]
    inferred: bool = False
    caused_by_node_ids: List[str] = field(default_factory=list)


@dataclass
class ChangeImpactReport:
    """Impact results for one changed node or a set of nodes in one file."""

    changed_node: Optional[GraphNode]
    changed_nodes: List[GraphNode]
    change_type: str
    directly_affected: List[ImpactPath]
    indirectly_affected: List[ImpactPath]
    all_affected: List[ImpactPath]
    maximum_impact_depth: int
    affected_count: int
    risk_level: str
    risk_rationale: str


@dataclass(frozen=True)
class ImpactSummary:
    """Compact change-impact counts and static risk classification."""

    changed_node: Optional[GraphNode]
    change_type: str
    direct_count: int
    indirect_count: int
    affected_count: int
    maximum_impact_depth: int
    risk_level: str
    risk_rationale: str


class ChangeImpactAnalyzer:
    """Analyze reverse dependency impacts from an existing GraphIndex.

    Since graph edges point from a dependent to its dependency, impact walks
    incoming edges from the changed node. By default CALLS, IMPORTS,
    DEPENDS_ON, and INHERITS are dependency relationships. CONTAINS is omitted
    because it represents structural ownership rather than dependency; callers
    may opt into it explicitly with ``relationship_types``.
    """

    _SUPPORTED_CHANGE_TYPES = {"modify", "delete"}

    def __init__(
        self,
        graph_index: GraphIndex,
        relationship_types: Iterable[str] = DEFAULT_IMPACT_RELATIONSHIPS,
    ) -> None:
        self.graph_index = graph_index
        self.traversal = GraphTraversalEngine(graph_index)
        if isinstance(relationship_types, str):
            relationship_types = [relationship_types]
        relationships = list(relationship_types)
        if any(not isinstance(edge_type, str) for edge_type in relationships):
            raise ValueError("relationship_types must contain only strings")
        self.relationship_types = frozenset(relationships)

    @classmethod
    def _validate_change_type(cls, change_type: str) -> None:
        if change_type not in cls._SUPPORTED_CHANGE_TYPES:
            raise ValueError("change_type must be 'modify' or 'delete'")

    @staticmethod
    def _risk_level(direct_count: int, affected_count: int) -> Tuple[str, str]:
        if affected_count >= 10 or direct_count >= 5:
            return "critical", "Static heuristic: at least 10 affected nodes or 5 confirmed direct dependents."
        if affected_count >= 5 or direct_count >= 3:
            return "high", "Static heuristic: at least 5 affected nodes or 3 confirmed direct dependents."
        if affected_count >= 2:
            return "medium", "Static heuristic: at least 2 nodes are affected."
        return "low", "Static heuristic: fewer than 2 nodes are affected."

    def _empty_report(
        self,
        change_type: str,
        changed_node: Optional[GraphNode] = None,
        changed_nodes: Optional[List[GraphNode]] = None,
    ) -> ChangeImpactReport:
        risk_level, rationale = self._risk_level(0, 0)
        return ChangeImpactReport(
            changed_node=changed_node,
            changed_nodes=changed_nodes or [],
            change_type=change_type,
            directly_affected=[],
            indirectly_affected=[],
            all_affected=[],
            maximum_impact_depth=0,
            affected_count=0,
            risk_level=risk_level,
            risk_rationale=rationale,
        )

    def _impact_path(self, changed_id: str, affected_id: str) -> Optional[ImpactPath]:
        shortest_path = self.traversal.shortest_path(
            affected_id,
            changed_id,
            edge_types=self.relationship_types,
        )
        if not shortest_path:
            return None
        shortest_distance = len(shortest_path) - 1

        # State values are ordered by inferred-edge count, then by the full
        # path and edge sequence for deterministic ties at each BFS depth.
        frontier = {
            affected_id: (0, (affected_id,), (), ())
        }
        for _ in range(shortest_distance):
            next_frontier = {}
            for source_id, state in sorted(frontier.items()):
                inferred_count, path_ids, relationship_types, edge_ids = state
                edges = sorted(
                    (
                        edge
                        for edge in self.graph_index.get_outgoing_edges(source_id)
                        if edge.type in self.relationship_types
                        and edge.target in self.graph_index.nodes_by_id
                        and edge.target not in path_ids
                    ),
                    key=lambda edge: (
                        edge.target,
                        edge.inferred,
                        edge.type,
                        edge.id,
                    ),
                )
                for edge in edges:
                    candidate = (
                        inferred_count + int(edge.inferred),
                        path_ids + (edge.target,),
                        relationship_types + (edge.type,),
                        edge_ids + (edge.id,),
                    )
                    previous = next_frontier.get(edge.target)
                    if previous is None or candidate < previous:
                        next_frontier[edge.target] = candidate
            frontier = next_frontier

        selected = frontier.get(changed_id)
        if selected is None:
            return None

        affected_node = self.graph_index.get_node(affected_id)
        if affected_node is None:
            return None

        inferred_count, native_path, native_relationships, _ = selected
        return ImpactPath(
            affected_node=affected_node,
            distance=shortest_distance,
            path_node_ids=list(reversed(native_path)),
            relationship_types=list(reversed(native_relationships)),
            inferred=inferred_count > 0,
            caused_by_node_ids=[changed_id],
        )

    def _analyze_changed_nodes(
        self,
        changed_nodes: List[GraphNode],
        change_type: str,
        max_depth: Optional[int],
    ) -> ChangeImpactReport:
        self._validate_change_type(change_type)
        GraphTraversalEngine._validate_max_depth(max_depth)
        # Delegate max_depth validation and reverse BFS reachability to the
        # shared traversal engine for each changed seed.
        candidates: Dict[str, List[ImpactPath]] = {}
        changed_ids = {node.id for node in changed_nodes}

        for changed_node in changed_nodes:
            dependents = self.traversal.upstream(
                changed_node.id,
                max_depth=max_depth,
                edge_types=self.relationship_types,
            )
            for dependent in dependents:
                if dependent.id in changed_ids:
                    continue
                impact_path = self._impact_path(changed_node.id, dependent.id)
                if impact_path is not None:
                    candidates.setdefault(dependent.id, []).append(impact_path)

        all_affected: List[ImpactPath] = []
        for affected_id in sorted(candidates):
            paths = candidates[affected_id]
            selected = min(
                paths,
                key=lambda path: (
                    path.distance,
                    path.inferred,
                    tuple(path.path_node_ids),
                    tuple(path.relationship_types),
                ),
            )
            caused_by = sorted(
                {
                    path.caused_by_node_ids[0]
                    for path in paths
                }
            )
            all_affected.append(
                ImpactPath(
                    affected_node=selected.affected_node,
                    distance=selected.distance,
                    path_node_ids=selected.path_node_ids,
                    relationship_types=selected.relationship_types,
                    inferred=selected.inferred,
                    caused_by_node_ids=caused_by,
                )
            )

        all_affected.sort(key=lambda path: (path.distance, path.affected_node.id))
        directly_affected = [path for path in all_affected if path.distance == 1]
        indirectly_affected = [path for path in all_affected if path.distance > 1]
        max_impact_depth = max((path.distance for path in all_affected), default=0)
        risk_level, risk_rationale = self._risk_level(
            sum(1 for path in directly_affected if not path.inferred),
            len(all_affected),
        )

        return ChangeImpactReport(
            changed_node=changed_nodes[0] if len(changed_nodes) == 1 else None,
            changed_nodes=changed_nodes,
            change_type=change_type,
            directly_affected=directly_affected,
            indirectly_affected=indirectly_affected,
            all_affected=all_affected,
            maximum_impact_depth=max_impact_depth,
            affected_count=len(all_affected),
            risk_level=risk_level,
            risk_rationale=risk_rationale,
        )

    def analyze_node_change(
        self,
        node_id: str,
        change_type: str = "modify",
        max_depth: Optional[int] = None,
    ) -> ChangeImpactReport:
        """Analyze impacts of modifying/deleting a node.

        Unknown IDs return an empty report with ``changed_node=None``.
        ``max_depth`` follows GraphTraversalEngine validation and distance
        semantics; zero returns no affected nodes.
        """
        self._validate_change_type(change_type)
        GraphTraversalEngine._validate_max_depth(max_depth)
        changed_node = self.graph_index.get_node(node_id)
        if changed_node is None:
            return self._empty_report(change_type)
        return self._analyze_changed_nodes([changed_node], change_type, max_depth)

    def analyze_file_change(
        self,
        file_path: str,
        change_type: str = "modify",
        max_depth: Optional[int] = None,
    ) -> ChangeImpactReport:
        """Analyze the deduplicated impact of indexed nodes belonging to a file.

        No synthetic file node is created. If the file itself is indexed, it is
        included alongside symbols associated with that exact file path.
        """
        self._validate_change_type(change_type)
        GraphTraversalEngine._validate_max_depth(max_depth)
        changed_nodes = sorted(
            self.graph_index.get_nodes_by_file(file_path),
            key=lambda node: node.id,
        )
        if not changed_nodes:
            return self._empty_report(change_type)

        report = self._analyze_changed_nodes(changed_nodes, change_type, max_depth)
        file_node = next(
            (node for node in changed_nodes if node.type == "file"),
            None,
        )
        report.changed_node = file_node
        return report

    def get_direct_dependents(self, node_id: str) -> List[GraphNode]:
        """Return unique indexed nodes with an incoming configured dependency."""
        node = self.graph_index.get_node(node_id)
        if node is None:
            return []
        dependent_ids = {
            edge.source
            for edge in self.graph_index.get_incoming_edges(node_id)
            if edge.type in self.relationship_types
            and edge.source in self.graph_index.nodes_by_id
            and edge.source != node_id
        }
        return [
            self.graph_index.nodes_by_id[dependent_id]
            for dependent_id in sorted(dependent_ids)
        ]

    def get_impact_summary(
        self,
        node_id: str,
        max_depth: Optional[int] = None,
    ) -> ImpactSummary:
        """Return concise impact counts and explicitly heuristic risk."""
        report = self.analyze_node_change(node_id, max_depth=max_depth)
        return ImpactSummary(
            changed_node=report.changed_node,
            change_type=report.change_type,
            direct_count=len(report.directly_affected),
            indirect_count=len(report.indirectly_affected),
            affected_count=report.affected_count,
            maximum_impact_depth=report.maximum_impact_depth,
            risk_level=report.risk_level,
            risk_rationale=report.risk_rationale,
        )
