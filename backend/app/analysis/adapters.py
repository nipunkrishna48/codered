"""Local extraction interface. Resolution and cross-file indexing belong to later stages."""

from typing import Protocol, get_args

from .contracts import Capability, CapabilityName
from .definitions import LocalExtraction  # Re-exported for compatibility.
from .parsers import ParseResult
from .query import QueryEngine
from .syntax import PythonSyntax

__all__ = [
    "AdapterRegistry", "LanguageAdapter", "LocalExtraction", "ParseOnly",
    "PythonDefinitions", "EcmaDefinitions", "JavaDefinitions",
]


class LanguageAdapter(Protocol):
    name: str

    def capabilities(self, parsed: ParseResult) -> list[Capability]:
        """Declare local semantic capabilities; parsing is reported independently."""
        ...

    def extract(self, parsed: ParseResult, queries: QueryEngine) -> LocalExtraction:
        """Produce source-backed local entities, relationships and facts only."""
        ...


def _semantic(file: ParseResult, status: str, reason: str | None = None,
              constructs: list[str] | None = None, only: str = "definitions") -> list[Capability]:
    out = []
    for name in get_args(CapabilityName):
        if name == "parsing":
            continue
        if name == only:
            out.append(Capability(language=file.record.language, file=file.record.path, name=name,
                                  status=status, reason=reason,
                                  grammarVersion=file.parser.grammar_version,
                                  testedConstructs=sorted(constructs or [])))
        elif name in {"imports", "callSites"} and file.record.parseStatus == "parsed":
            out.append(Capability(language=file.record.language, file=file.record.path, name=name,
                                  status="partial", reason="Limited to tested source syntax.",
                                  grammarVersion=file.parser.grammar_version,
                                  testedConstructs=sorted(_SITE_CONSTRUCTS[file.record.language][name])))
        else:
            out.append(Capability(language=file.record.language, file=file.record.path, name=name,
                                  status="unsupported", reason="No extraction for this capability or parse status."))
    return out


_ECMA_SITES = {"imports": ["static import", "re-export", "literal require", "literal import()"],
               "callSites": ["direct", "member", "new", "spread"]}
_SITE_CONSTRUCTS = {
    "Python": {"imports": ["import", "from", "relative", "alias", "wildcard"],
               "callSites": ["direct", "member", "keyword", "starred"]},
    "JavaScript": _ECMA_SITES, "TypeScript": _ECMA_SITES,
    "Java": {"imports": ["explicit", "wildcard", "static"],
             "callSites": ["direct", "member", "constructor"]},
    "COBOL": {"imports": ["copy"],
              "callSites": ["perform", "call", "go_to"]},
}


def _with_sites(parsed, queries, local):
    from .sites import SiteLimit, Sites
    from .sites_python import PythonSites
    from .sites_tree import TreeSites
    from .syntax import issue

    if parsed.record.parseStatus != "parsed":
        return local
    sites = Sites(parsed, local)
    try:
        if isinstance(parsed.payload, PythonSyntax):
            PythonSites(parsed.payload, sites).visit(parsed.payload.tree)
        else:
            errors = TreeSites(parsed, sites).extract(queries)
            if errors:
                local.diagnostics.extend(errors)
                return local
        sites.literal_arguments()
    except SiteLimit:
        local.diagnostics.append(issue(parsed.source, "SITE_LIMIT", "Per-file site budget exceeded."))
    except Exception:
        local.diagnostics.append(issue(parsed.source, "SITE_FAILURE", "No reliable site output for this file."))
    else:
        local.facts.extend(sites.facts)
    return local


class ParseOnly:
    name = "parse_only"

    def capabilities(self, parsed: ParseResult) -> list[Capability]:
        return [Capability(language=parsed.record.language, file=parsed.record.path, name=name,
                           status="unsupported", reason="No semantic extraction implemented.")
                for name in get_args(CapabilityName) if name != "parsing"]

    def extract(self, parsed: ParseResult, queries: QueryEngine) -> LocalExtraction:
        return LocalExtraction()


class PythonDefinitions:
    name = "python_definitions"

    def capabilities(self, parsed: ParseResult) -> list[Capability]:
        from .extract_python import TESTED_CONSTRUCTS

        if isinstance(parsed.payload, PythonSyntax):
            return _semantic(parsed, "supported", constructs=TESTED_CONSTRUCTS)
        return _semantic(parsed, "partial", "Recovered syntax; only undamaged declarations extracted.",
                         ["module", "function_definition", "class_definition", "simple parameters"])

    def extract(self, parsed: ParseResult, queries: QueryEngine) -> LocalExtraction:
        from .extract_python import extract_python

        return _with_sites(parsed, queries, extract_python(parsed, queries))


class EcmaDefinitions:
    name = "ecma_definitions"

    def capabilities(self, parsed: ParseResult) -> list[Capability]:
        from .extract_ecma import TESTED_CONSTRUCTS

        reason = ("Recovered syntax; extraction limited to undamaged regions."
                  if parsed.record.parseStatus == "partial"
                  else "Tested constructs implemented; coverage is incomplete.")
        ts_only = {"interface_declaration", "type_alias_declaration", "enum_declaration",
                   "method_signature", "function_signature"}
        constructs = [c for c in TESTED_CONSTRUCTS
                      if parsed.record.language == "TypeScript" or c not in ts_only]
        return _semantic(parsed, "partial", reason, constructs)

    def extract(self, parsed: ParseResult, queries: QueryEngine) -> LocalExtraction:
        from .extract_ecma import extract_ecma

        return _with_sites(parsed, queries, extract_ecma(parsed, queries))


class JavaDefinitions:
    name = "java_definitions"

    def capabilities(self, parsed: ParseResult) -> list[Capability]:
        from .extract_java import TESTED_CONSTRUCTS

        reason = ("Recovered syntax; extraction limited to undamaged regions."
                  if parsed.record.parseStatus == "partial"
                  else "Tested constructs implemented; coverage is incomplete.")
        return _semantic(parsed, "partial", reason, TESTED_CONSTRUCTS)

    def extract(self, parsed: ParseResult, queries: QueryEngine) -> LocalExtraction:
        from .extract_java import extract_java

        return _with_sites(parsed, queries, extract_java(parsed, queries))


class CobolDefinitions:
    name = "cobol_definitions"

    def capabilities(self, parsed: ParseResult) -> list[Capability]:
        from .extract_cobol import TESTED_CONSTRUCTS

        reason = ("Tested constructs implemented; coverage is a regex subset of COBOL-85.")
        return _semantic(parsed, "partial", reason, TESTED_CONSTRUCTS)

    def extract(self, parsed: ParseResult, queries: QueryEngine) -> LocalExtraction:
        from .extract_cobol import extract_cobol
        from .sites import SiteLimit, Sites
        from .syntax import CobolSyntax, issue

        if not isinstance(parsed.payload, CobolSyntax):
            return LocalExtraction()
        local, events = extract_cobol(parsed)
        sites = Sites(parsed, local)
        try:
            for kind, owner, ref, data in events:
                if kind == "call":
                    extra = {"section": data["section"]} if data.get("section") else {}
                    sites.call(owner, ref, data["callee"], None, None, data["syntax"], [], **extra)
                else:
                    sites.imported(owner, ref, data["module"], data["syntax"], [], {})
        except SiteLimit:
            local.diagnostics.append(issue(parsed.source, "SITE_LIMIT", "Per-file site budget exceeded."))
            return local
        except Exception:
            local.diagnostics.append(issue(parsed.source, "SITE_FAILURE", "No reliable site output for this file."))
            return local
        local.facts.extend(sites.facts)
        return local


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[tuple[str, str], LanguageAdapter] = {}
        self.fallback = ParseOnly()

    @classmethod
    def core(cls) -> "AdapterRegistry":
        registry = cls()
        python = PythonDefinitions()
        registry.register("python", "python_ast", python)
        registry.register("python", "tree_sitter", python)
        ecma = EcmaDefinitions()
        for variant in ("javascript", "jsx", "typescript", "tsx"):
            registry.register(variant, "tree_sitter", ecma)
        registry.register("java", "tree_sitter", JavaDefinitions())
        registry.register("cobol", "cobol_regex", CobolDefinitions())
        return registry

    def register(self, variant: str, backend: str, adapter: LanguageAdapter) -> None:
        key = variant, backend
        if key in self._adapters:
            raise ValueError("duplicate adapter registration")
        self._adapters[key] = adapter

    def version(self, variant: str, backend: str | None) -> str:
        adapter = self._adapters.get((variant, backend), self.fallback)
        return getattr(adapter, "version", type(adapter).__qualname__)

    def select(self, parsed: ParseResult) -> LanguageAdapter | None:
        if parsed.payload is None or parsed.backend_used is None:
            return None
        return self._adapters.get((parsed.parser.variant, parsed.backend_used), self.fallback)
