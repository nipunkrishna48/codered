from dataclasses import dataclass, field
from fnmatch import fnmatch
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from app.graph_engine.indexes import GraphIndex


@dataclass(frozen=True)
class ArchitectureFinding:
    """A deterministic architecture analysis finding."""

    finding_id: str
    category: str
    severity: str
    title: str
    description: str
    affected_nodes: List[str]
    evidence: Dict[str, Any]
    confidence: float


@dataclass
class ArchitectureReport:
    """Summary of architecture analysis for one graph snapshot."""

    total_modules: int
    total_dependencies: int
    circular_dependencies: List[List[str]] = field(default_factory=list)
    highly_coupled_modules: List[str] = field(default_factory=list)
    isolated_modules: List[str] = field(default_factory=list)
    architectural_violations: List[ArchitectureFinding] = field(default_factory=list)
    findings: List[ArchitectureFinding] = field(default_factory=list)
    dependency_data_available: bool = False


class ArchitectureAnalyzer:
    """Analyze module-level architecture using an existing GraphIndex.

    The module graph is derived only from GraphNode objects of type ``module``
    and GraphEdge objects of type ``DEPENDS_ON``. Existing IMPORTS edges are
    intentionally not promoted to module dependencies because the analyzer
    cannot reliably determine module membership from that relationship alone.
    """

    def __init__(
        self,
        graph_index: GraphIndex,
        coupling_threshold: int = 5,
        incoming_coupling_threshold: Optional[int] = None,
        outgoing_coupling_threshold: Optional[int] = None,
        layer_rules: Optional[Dict[str, Iterable[str]]] = None,
        layer_dependency_rules: Optional[Dict[str, Iterable[str]]] = None,
        **kwargs: Any,
    ) -> None:
        if isinstance(coupling_threshold, bool) or not isinstance(coupling_threshold, int) or coupling_threshold < 1:
            raise ValueError("coupling_threshold must be a positive integer")
        if incoming_coupling_threshold is not None:
            if (
                isinstance(incoming_coupling_threshold, bool)
                or not isinstance(incoming_coupling_threshold, int)
                or incoming_coupling_threshold < 1
            ):
                raise ValueError("incoming_coupling_threshold must be a positive integer")
        if outgoing_coupling_threshold is not None:
            if (
                isinstance(outgoing_coupling_threshold, bool)
                or not isinstance(outgoing_coupling_threshold, int)
                or outgoing_coupling_threshold < 1
            ):
                raise ValueError("outgoing_coupling_threshold must be a positive integer")

        self.graph_index = graph_index
        self.coupling_threshold = coupling_threshold
        self.incoming_coupling_threshold = (
            incoming_coupling_threshold
            if incoming_coupling_threshold is not None
            else coupling_threshold
        )
        self.outgoing_coupling_threshold = (
            outgoing_coupling_threshold
            if outgoing_coupling_threshold is not None
            else coupling_threshold
        )

        alias_layer_rules = kwargs.pop(
            "layers",
            kwargs.pop("path_layer_rules", None),
        )
        alias_dependency_rules = kwargs.pop(
            "allowed_dependencies",
            kwargs.pop(
                "allowed_layer_dependencies",
                kwargs.pop("dependency_rules", None),
            ),
        )
        if kwargs:
            unsupported = ", ".join(sorted(kwargs))
            raise TypeError(f"Unsupported ArchitectureAnalyzer options: {unsupported}")

        self.layer_rules = self._normalize_rules(
            layer_rules if layer_rules is not None else alias_layer_rules
        )
        self.layer_dependency_rules = self._normalize_rule_values(
            layer_dependency_rules if layer_dependency_rules is not None else alias_dependency_rules
        )

    @staticmethod
    def _normalize_rule_values(
        rules: Optional[Dict[str, Iterable[str]]],
    ) -> Dict[str, Set[str]]:
        if rules is None:
            return {}
        normalized: Dict[str, Set[str]] = {}
        for source, targets in rules.items():
            if isinstance(targets, str):
                normalized[source] = {targets}
            else:
                normalized[source] = set(targets)
        return normalized

    @staticmethod
    def _normalize_rules(
        rules: Optional[Dict[str, Iterable[str]]],
    ) -> Dict[str, List[str]]:
        if rules is None:
            return {}
        normalized: Dict[str, List[str]] = {}
        for layer, patterns in rules.items():
            if isinstance(patterns, str):
                normalized[layer] = [patterns]
            else:
                normalized[layer] = list(patterns)
        return normalized

    def _module_nodes(self) -> List[Any]:
        return sorted(
            self.graph_index.get_nodes_by_type("module"),
            key=lambda node: node.id,
        )

    def _module_dependency_edges(self) -> List[Any]:
        module_ids = {node.id for node in self._module_nodes()}
        return [
            edge
            for edge in self.graph_index.get_edges_by_type("DEPENDS_ON")
            if getattr(edge, "source", None) in module_ids
            and getattr(edge, "target", None) in module_ids
        ]

    def _module_graph(self) -> Tuple[Dict[str, Set[str]], Dict[str, Set[str]]]:
        module_ids = {node.id for node in self._module_nodes()}
        outgoing = {module_id: set() for module_id in module_ids}
        incoming = {module_id: set() for module_id in module_ids}

        for edge in self._module_dependency_edges():
            source = edge.source
            target = edge.target
            outgoing[source].add(target)
            incoming[target].add(source)
        return outgoing, incoming

    @staticmethod
    def _canonical_cycle(nodes: Set[str]) -> List[str]:
        return sorted(nodes)

    def detect_circular_dependencies(self) -> List[List[str]]:
        """Detect module cycles using Tarjan strongly connected components."""
        outgoing, _ = self._module_graph()
        index = 0
        indices: Dict[str, int] = {}
        lowlinks: Dict[str, int] = {}
        stack: List[str] = []
        on_stack: Set[str] = set()
        components: List[Set[str]] = []

        def visit(node_id: str) -> None:
            nonlocal index
            indices[node_id] = index
            lowlinks[node_id] = index
            index += 1
            stack.append(node_id)
            on_stack.add(node_id)

            for target_id in sorted(outgoing[node_id]):
                if target_id not in indices:
                    visit(target_id)
                    lowlinks[node_id] = min(lowlinks[node_id], lowlinks[target_id])
                elif target_id in on_stack:
                    lowlinks[node_id] = min(lowlinks[node_id], indices[target_id])

            if lowlinks[node_id] == indices[node_id]:
                component: Set[str] = set()
                while True:
                    member = stack.pop()
                    on_stack.remove(member)
                    component.add(member)
                    if member == node_id:
                        break
                components.append(component)

        for module_id in sorted(outgoing):
            if module_id not in indices:
                visit(module_id)

        cycles: List[List[str]] = []
        seen: Set[Tuple[str, ...]] = set()
        for component in components:
            is_self_loop = len(component) == 1 and next(iter(component)) in outgoing[next(iter(component))]
            if len(component) > 1 or is_self_loop:
                canonical = tuple(self._canonical_cycle(component))
                if canonical not in seen:
                    seen.add(canonical)
                    cycles.append(list(canonical))
        return sorted(cycles, key=lambda cycle: tuple(cycle))

    def detect_cycles(self) -> List[List[str]]:
        """Alias for circular dependency detection."""
        return self.detect_circular_dependencies()

    def has_usable_module_dependency_data(self) -> bool:
        """Return whether at least one valid module-to-module dependency exists."""
        return bool(self._module_dependency_edges())

    def _cycle_internal_edges(self, cycle: List[str]) -> List[Dict[str, Any]]:
        """Return deterministic evidence for internal DEPENDS_ON edges in an SCC."""
        cycle_ids = set(cycle)
        edges = [
            {
                "edge_id": edge.id,
                "source": edge.source,
                "target": edge.target,
                "source_module": edge.source,
                "target_module": edge.target,
                "edge_type": edge.type,
            }
            for edge in self._module_dependency_edges()
            if edge.source in cycle_ids and edge.target in cycle_ids
        ]
        return sorted(
            edges,
            key=lambda evidence: (
                evidence["source"],
                evidence["target"],
                evidence["edge_id"],
            ),
        )

    def get_coupling_metrics(self) -> Dict[str, Dict[str, int]]:
        """Return incoming, outgoing, and total direct dependency counts."""
        outgoing, incoming = self._module_graph()
        return {
            module_id: {
                "incoming": len(incoming[module_id]),
                "outgoing": len(outgoing[module_id]),
                "total": len(incoming[module_id]) + len(outgoing[module_id]),
            }
            for module_id in sorted(outgoing)
        }

    def analyze_coupling(self) -> Dict[str, Dict[str, int]]:
        """Return direct module coupling metrics."""
        return self.get_coupling_metrics()

    def find_highly_coupled_modules(self) -> List[str]:
        """Identify modules at or above configured incoming or outgoing thresholds."""
        highly_coupled: List[str] = []
        for module_id, metrics in self.get_coupling_metrics().items():
            if (
                metrics["incoming"] >= self.incoming_coupling_threshold
                or metrics["outgoing"] >= self.outgoing_coupling_threshold
            ):
                highly_coupled.append(module_id)
        return sorted(highly_coupled)

    def find_isolated_modules(self) -> List[str]:
        """Identify known module nodes with no incoming or outgoing DEPENDS_ON edge."""
        if not self.has_usable_module_dependency_data():
            return []
        outgoing, incoming = self._module_graph()
        return sorted(
            module_id
            for module_id in outgoing
            if not outgoing[module_id] and not incoming[module_id]
        )

    def detect_isolated_modules(self) -> List[str]:
        """Alias for isolated module detection."""
        return self.find_isolated_modules()

    @staticmethod
    def _normalize_path(path: str) -> str:
        return path.replace("\\", "/").strip().strip("/")

    def _path_matches_rule(self, module_path: str, pattern: str) -> bool:
        normalized_path = self._normalize_path(module_path).lower()
        normalized_pattern = self._normalize_path(pattern).lower()
        if not normalized_pattern:
            return False
        if fnmatch(normalized_path, normalized_pattern):
            return True
        if "*" not in normalized_pattern and normalized_path == normalized_pattern:
            return True
        if "*" not in normalized_pattern and normalized_path.startswith(normalized_pattern + "/"):
            return True
        return False

    def assign_layers(self) -> Dict[str, Optional[str]]:
        """Assign module IDs to layers only when exactly one rule is matched."""
        assignments: Dict[str, Optional[str]] = {}
        for node in self._module_nodes():
            module_path = getattr(node, "file_path", "") or ""
            matches = [
                layer
                for layer, patterns in self.layer_rules.items()
                if any(self._path_matches_rule(module_path, pattern) for pattern in patterns)
            ]
            unique_matches = sorted(set(matches))
            assignments[node.id] = unique_matches[0] if len(unique_matches) == 1 else None
        return dict(sorted(assignments.items()))

    def detect_layers(self) -> Dict[str, Optional[str]]:
        """Alias for inspectable layer assignment."""
        return self.assign_layers()

    def detect_architectural_violations(self) -> List[ArchitectureFinding]:
        """Detect configured allowed-layer dependency violations."""
        if not self.layer_dependency_rules:
            return []

        assignments = self.assign_layers()
        violations: List[ArchitectureFinding] = []
        for edge in sorted(
            self._module_dependency_edges(),
            key=lambda item: (item.source, item.target, item.id),
        ):
            source_layer = assignments.get(edge.source)
            target_layer = assignments.get(edge.target)
            if source_layer is None or target_layer is None:
                continue
            allowed_targets = self.layer_dependency_rules.get(source_layer)
            if allowed_targets is None:
                continue
            if target_layer not in allowed_targets:
                finding_id = f"layer-violation:{edge.source}->{edge.target}"
                violations.append(
                    ArchitectureFinding(
                        finding_id=finding_id,
                        category="architectural_violation",
                        severity="high",
                        title=f"Invalid {source_layer} to {target_layer} dependency",
                        description=(
                            f"Module '{edge.source}' is in layer '{source_layer}', but it "
                            f"depends on module '{edge.target}' in layer '{target_layer}'."
                        ),
                        affected_nodes=[edge.source, edge.target],
                        evidence={
                            "source_module": edge.source,
                            "target_module": edge.target,
                            "source_layer": source_layer,
                            "target_layer": target_layer,
                            "allowed_target_layers": sorted(allowed_targets),
                            "edge_id": edge.id,
                            "edge_type": edge.type,
                        },
                        confidence=0.95,
                    )
                )
        return violations

    def detect_violations(self) -> List[ArchitectureFinding]:
        """Alias for architectural violation detection."""
        return self.detect_architectural_violations()

    def analyze(self) -> ArchitectureReport:
        """Run module architecture analysis and return a deterministic report."""
        module_nodes = self._module_nodes()
        module_dependencies = self._module_dependency_edges()
        cycles = self.detect_circular_dependencies()
        highly_coupled = self.find_highly_coupled_modules()
        isolated = self.find_isolated_modules()
        violations = self.detect_architectural_violations()

        findings: List[ArchitectureFinding] = []

        for cycle_number, cycle in enumerate(cycles, start=1):
            internal_edges = self._cycle_internal_edges(cycle)
            findings.append(
                ArchitectureFinding(
                    finding_id=f"cycle-{cycle_number}",
                    category="circular_dependency",
                    severity="high",
                    title=f"Circular dependency involving {len(cycle)} modules",
                    description=(
                        "A strongly connected module dependency component was detected. "
                        "This finding represents the component, not an enumeration of every simple cycle."
                    ),
                    affected_nodes=cycle,
                    evidence={
                        "modules": cycle,
                        "relationship": "DEPENDS_ON",
                        "cycle_detection": "tarjan_strongly_connected_components",
                        "component_scope": "strongly_connected_component",
                        "simple_cycles_enumerated": False,
                        "internal_edges": internal_edges,
                    },
                    confidence=1.0,
                )
            )

        coupling_metrics = self.get_coupling_metrics()
        for module_id in highly_coupled:
            metrics = coupling_metrics[module_id]
            findings.append(
                ArchitectureFinding(
                    finding_id=f"coupling:{module_id}",
                    category="high_coupling",
                    severity="medium",
                    title=f"Highly coupled module: {module_id}",
                    description=(
                        f"Module has {metrics['incoming']} incoming and "
                        f"{metrics['outgoing']} outgoing direct dependencies."
                    ),
                    affected_nodes=[module_id],
                    evidence={
                        "incoming": metrics["incoming"],
                        "outgoing": metrics["outgoing"],
                        "total": metrics["total"],
                        "incoming_threshold": self.incoming_coupling_threshold,
                        "outgoing_threshold": self.outgoing_coupling_threshold,
                        "relationship": "DEPENDS_ON",
                    },
                    confidence=1.0,
                )
            )

        for module_id in isolated:
            findings.append(
                ArchitectureFinding(
                    finding_id=f"isolation:{module_id}",
                    category="isolated_module",
                    severity="low",
                    title=f"Isolated module: {module_id}",
                    description=(
                        "The module is known to the graph but has no incoming or "
                        "outgoing DEPENDS_ON relationship."
                    ),
                    affected_nodes=[module_id],
                    evidence={
                        "incoming": 0,
                        "outgoing": 0,
                        "relationship": "DEPENDS_ON",
                    },
                    confidence=0.9,
                )
            )

        findings.extend(violations)
        findings.sort(
            key=lambda finding: (
                finding.category,
                finding.finding_id,
                tuple(finding.affected_nodes),
            )
        )

        return ArchitectureReport(
            total_modules=len(module_nodes),
            total_dependencies=len(module_dependencies),
            dependency_data_available=self.has_usable_module_dependency_data(),
            circular_dependencies=cycles,
            highly_coupled_modules=highly_coupled,
            isolated_modules=isolated,
            architectural_violations=violations,
            findings=findings,
        )

    def analyze_architecture(self) -> ArchitectureReport:
        """Alias for analyze."""
        return self.analyze()
