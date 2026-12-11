"""Local extraction interface. Resolution and cross-file indexing belong to later stages."""

from typing import Protocol, get_args

from pydantic import Field

from .contracts import Capability, CapabilityName, Edge, Fact, Node, Record
from .parsers import ParseResult
from .query import QueryEngine


class LocalExtraction(Record):
    nodes: list[Node] = Field(default_factory=list)
    edges: list[Edge] = Field(default_factory=list)
    facts: list[Fact] = Field(default_factory=list)


class LanguageAdapter(Protocol):
    name: str

    def capabilities(self, parsed: ParseResult) -> list[Capability]:
        """Declare local semantic capabilities; parsing is reported independently."""
        ...

    def extract(self, parsed: ParseResult, queries: QueryEngine) -> LocalExtraction:
        """Produce source-backed local entities, relationships and facts only."""
        ...


class ParseOnly:
    name = "parse_only"

    def capabilities(self, parsed: ParseResult) -> list[Capability]:
        return [Capability(language=parsed.record.language, file=parsed.record.path, name=name,
                           status="unsupported", reason="No semantic extraction implemented.")
                for name in get_args(CapabilityName) if name != "parsing"]

    def extract(self, parsed: ParseResult, queries: QueryEngine) -> LocalExtraction:
        return LocalExtraction()


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[tuple[str, str], LanguageAdapter] = {}
        self.fallback = ParseOnly()

    def register(self, variant: str, backend: str, adapter: LanguageAdapter) -> None:
        key = variant, backend
        if key in self._adapters:
            raise ValueError("duplicate adapter registration")
        self._adapters[key] = adapter

    def select(self, parsed: ParseResult) -> LanguageAdapter | None:
        if parsed.payload is None or parsed.backend_used is None:
            return None
        return self._adapters.get((parsed.parser.variant, parsed.backend_used), self.fallback)
