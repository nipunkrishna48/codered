from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable, Literal, Optional

from app.graph_engine.indexes import GraphIndex
from app.models.schemas import GraphNode


MatchType = Literal["exact", "case_insensitive_exact", "prefix", "substring", "fuzzy"]


@dataclass(frozen=True)
class SearchResult:
    """A ranked graph-node match returned by SymbolSearchEngine."""

    node: GraphNode
    score: float
    match_type: MatchType

    @property
    def matched_node(self) -> GraphNode:
        """Compatibility name for callers that describe the match as a node."""
        return self.node

    @property
    def relevance_score(self) -> float:
        """Compatibility name for callers that describe score as relevance."""
        return self.score


class SymbolSearchEngine:
    """Deterministic symbol search backed by an existing GraphIndex."""

    _MATCH_CATEGORY = {
        "exact": 0,
        "case_insensitive_exact": 1,
        "prefix": 2,
        "substring": 3,
        "fuzzy": 4,
    }

    def __init__(self, graph_index: GraphIndex) -> None:
        self.graph_index = graph_index

    @staticmethod
    def _ratio(query: str, candidate: str) -> float:
        if not query or not candidate:
            return 0.0
        return SequenceMatcher(None, query, candidate).ratio()

    @staticmethod
    def _candidate_text(node: GraphNode) -> tuple[str, str]:
        name = getattr(node, "name", None)
        label = getattr(node, "label", None)
        name_text = name if isinstance(name, str) else ""
        label_text = label if isinstance(label, str) else ""
        return name_text, label_text

    def _matches_for_node(self, query: str, node: GraphNode) -> Optional[tuple[MatchType, float]]:
        name, label = self._candidate_text(node)
        candidates = [text for text in (name, label) if text]
        if not candidates:
            return None

        query_lower = query.lower()
        candidate_lowers = [candidate.lower() for candidate in candidates]

        if any(query == candidate for candidate in candidates):
            return "exact", 100.0
        if any(query_lower == candidate_lower for candidate_lower in candidate_lowers):
            return "case_insensitive_exact", 95.0

        prefix_candidates = [
            candidate
            for candidate, candidate_lower in zip(candidates, candidate_lowers)
            if candidate_lower.startswith(query_lower)
        ]
        if prefix_candidates:
            lengths = [
                len(query) / max(len(candidate), 1)
                for candidate in prefix_candidates
            ]
            strength = max(lengths)
            return "prefix", 80.0 + 15.0 * strength

        substring_candidates = [
            candidate
            for candidate, candidate_lower in zip(candidates, candidate_lowers)
            if query_lower in candidate_lower
        ]
        if substring_candidates:
            lengths = [
                len(query) / max(len(candidate), 1)
                for candidate in substring_candidates
            ]
            strength = max(lengths)
            return "substring", 60.0 + 15.0 * strength

        if len(query) < 3:
            return None

        fuzzy_ratios = [
            self._ratio(query_lower, candidate_lower)
            for candidate_lower in candidate_lowers
        ]
        fuzzy_ratio = max(fuzzy_ratios, default=0.0)

        if len(query) == 3:
            threshold = 0.82
        else:
            threshold = 0.72

        if fuzzy_ratio >= threshold:
            return "fuzzy", 30.0 + 30.0 * fuzzy_ratio
        return None

    def search(
        self,
        query: str,
        symbol_type: Optional[str] = None,
        file_path: Optional[str] = None,
        limit: int = 20,
    ) -> list[SearchResult]:
        """Search indexed symbols deterministically, with optional filters."""
        if not isinstance(query, str) or not query.strip():
            return []
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            return []

        normalized_query = query.strip()
        candidates: Iterable[GraphNode] = self.graph_index.nodes_by_id.values()

        if symbol_type:
            type_matches = self.graph_index.get_nodes_by_type(symbol_type)
            if file_path:
                allowed_ids = {
                    node.id
                    for node in self.graph_index.get_nodes_by_file(file_path)
                    if getattr(node, "type", None) == symbol_type
                }
                candidates = [node for node in type_matches if node.id in allowed_ids]
            else:
                candidates = type_matches
        elif file_path:
            candidates = self.graph_index.get_nodes_by_file(file_path)

        results: list[SearchResult] = []
        for node in candidates:
            match = self._matches_for_node(normalized_query, node)
            if match is None:
                continue
            match_type, score = match
            results.append(
                SearchResult(
                    node=node,
                    score=round(score, 6),
                    match_type=match_type,
                )
            )

        results.sort(
            key=lambda result: (
                self._MATCH_CATEGORY[result.match_type],
                -result.score,
                result.node.name.lower(),
                getattr(result.node, "file_path", "") or "",
                result.node.id,
            )
        )
        return results[:limit]
