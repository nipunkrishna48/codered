"""Execute analyzer-owned queries. Only grouped original-source spans leave this module."""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib.resources import files
from threading import Lock
from typing import TYPE_CHECKING

from .contracts import Diagnostic, SourceReference
from .parsers import ParseResult
from .syntax import issue

if TYPE_CHECKING:
    from tree_sitter import Language, Query


@dataclass(frozen=True)
class QueryResource:
    filename: str
    variants: tuple[str, ...]
    max_matches: int = 256

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-zA-Z0-9_-]+\.scm", self.filename):
            raise ValueError("expected a query resource basename")


DECLARATIONS = {
    variant: resource
    for resource in (
        QueryResource("python.scm", ("python",)),
        QueryResource("ecma.scm", ("javascript", "jsx", "typescript", "tsx")),
        QueryResource("java.scm", ("java",)),
    )
    for variant in resource.variants
}

RECOVERED_DEFINITIONS = QueryResource("python_definitions.scm", ("python",), 4096)
SITE_QUERIES = {
    variant: resource for resource in (
        QueryResource("ecma_sites.scm", ("javascript", "jsx", "typescript", "tsx"), 16384),
        QueryResource("java_sites.scm", ("java",), 16384),
    ) for variant in resource.variants
}


@dataclass(frozen=True)
class CaptureMatch:
    pattern_index: int
    captures: dict[str, tuple[SourceReference, ...]]


@dataclass(frozen=True)
class QueryResult:
    matches: tuple[CaptureMatch, ...]
    diagnostics: tuple[Diagnostic, ...] = ()


class QueryEngine:
    def __init__(self) -> None:
        self._compiled: dict[tuple[str, Language, str], Query] = {}
        self._lock = Lock()

    def _compile(self, variant: str, language: Language, filename: str) -> Query:
        from tree_sitter import Query

        key = variant, language, filename
        with self._lock:
            if key not in self._compiled:
                text = files("app.analysis").joinpath("queries", filename).read_text(encoding="utf-8")
                self._compiled[key] = Query(language, text)
            return self._compiled[key]

    def run(self, parsed: ParseResult, resource: QueryResource) -> QueryResult:
        def failure(code: str, message: str) -> QueryResult:
            return QueryResult((), (issue(parsed.source, code, message),))

        if parsed.backend_used != "tree_sitter" or parsed.payload is None:
            return failure("QUERY_BACKEND", "Query requires a usable Tree-sitter parse.")
        variant = parsed.parser.variant
        if variant not in resource.variants:
            return failure("QUERY_GRAMMAR", "Query is not declared for this grammar variant.")
        try:
            from tree_sitter import QueryCursor, Tree
        except ImportError:
            return failure("QUERY_INCOMPATIBLE", "Binding lacks the required query API.")

        tree = parsed.payload
        if not isinstance(tree, Tree):
            return failure("QUERY_BACKEND", "Unexpected syntax payload for Tree-sitter query.")
        try:
            query = self._compile(variant, tree.language, resource.filename)
        except OSError:
            return failure("QUERY_RESOURCE", "Query resource is missing or unreadable.")
        except ValueError:
            return failure("QUERY_INVALID", "Query could not be compiled for this grammar.")
        except Exception:
            return failure("QUERY_INCOMPATIBLE", "Binding could not initialize the query.")
        try:
            cursor = QueryCursor(query, match_limit=1024)
            matches = cursor.matches(tree.root_node)
            if cursor.did_exceed_match_limit or len(matches) > resource.max_matches:
                return failure("QUERY_LIMIT", "Query probe exceeded its match budget.")
            groups = tuple(CaptureMatch(index, {
                name: tuple(parsed.source.span(n.start_byte, n.end_byte) for n in nodes)
                for name, nodes in captures.items()
            }) for index, captures in matches)
        except Exception:
            return failure("QUERY_FAILURE", "Query execution failed.")
        return QueryResult(groups)
