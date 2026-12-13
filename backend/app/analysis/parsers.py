"""Registry of trusted offline parser factories; detection is supplied by the scanner."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from threading import Lock
from typing import Literal

from .contracts import Diagnostic, FileRecord, ParseStatus, Record, SourceReference
from .scanner import ScannedFile
from .source import SourceBytes
from .syntax import CobolRegex, PythonAST, Syntax, SyntaxBackend, TreeSitter, issue


class ParserInfo(Record, frozen=True):
    language: str
    variant: str
    backend: str | None
    availability: Literal["available", "unregistered", "unavailable", "incompatible"]
    backend_version: str | None = None
    grammar_version: str | None = None
    abi: int | None = None


@dataclass(frozen=True)
class ParseResult:
    record: FileRecord
    parser: ParserInfo
    source: SourceBytes
    payload: object | None
    diagnostics: tuple[Diagnostic, ...]

    @property
    def backend_used(self) -> str | None:
        return self.parser.backend if self.parser.availability == "available" else None

    @property
    def recovery_regions(self) -> tuple[SourceReference, ...]:
        return tuple(d.source for d in self.diagnostics if d.source is not None)


@dataclass(frozen=True)
class _Registration:
    language: str
    load: Callable[[], SyntaxBackend]
    recovery: str | None


class ParserRegistry:
    """Register before use. First backend per variant is primary; explicit selection never recovers."""

    def __init__(self) -> None:
        self._registrations: dict[tuple[str, str], _Registration] = {}
        self._primary: dict[str, str] = {}
        self._loaded: dict[tuple[str, str], tuple[ParserInfo, SyntaxBackend | None]] = {}
        self._lock = Lock()

    @classmethod
    def core(cls) -> "ParserRegistry":
        registry = cls()
        registry.register("Python", "python", "python_ast", PythonAST, recovery="tree_sitter")
        registry.register("COBOL", "cobol", "cobol_regex", CobolRegex)
        for language, variant, module, factory in (
            ("Python", "python", "tree_sitter_python", "language"),
            ("JavaScript", "javascript", "tree_sitter_javascript", "language"),
            ("JavaScript", "jsx", "tree_sitter_javascript", "language"),
            ("TypeScript", "typescript", "tree_sitter_typescript", "language_typescript"),
            ("TypeScript", "tsx", "tree_sitter_typescript", "language_tsx"),
            ("Java", "java", "tree_sitter_java", "language"),
        ):
            registry.register(language, variant, "tree_sitter", partial(TreeSitter, module, factory))
        return registry

    def register(self, language: str, variant: str, backend: str, load: Callable[[], SyntaxBackend],
                 *, recovery: str | None = None) -> None:
        key = variant, backend
        if key in self._registrations:
            raise ValueError("duplicate parser registration")
        primary = self._primary.setdefault(variant, backend)
        if primary != backend and self._registrations[variant, primary].language != language:
            raise ValueError("variant already belongs to another language")
        self._registrations[key] = _Registration(language, load, recovery)

    def registered(self) -> tuple[tuple[str, str], ...]:
        return tuple(sorted(self._registrations))

    def _load(self, key: tuple[str, str]) -> tuple[ParserInfo, SyntaxBackend | None]:
        with self._lock:
            if key not in self._loaded:
                spec = self._registrations[key]
                fields = dict(language=spec.language, variant=key[0], backend=key[1])
                engine = None
                try:
                    engine = spec.load()
                    info = ParserInfo(**fields, availability="available", backend_version=engine.backend_version,
                                      grammar_version=engine.grammar_version, abi=engine.abi)
                except (ImportError, FileNotFoundError):
                    info = ParserInfo(**fields, availability="unavailable")
                except Exception:
                    info = ParserInfo(**fields, availability="incompatible")
                self._loaded[key] = info, engine if info.availability == "available" else None
            return self._loaded[key]

    def availability(self, variant: str, backend: str | None = None) -> ParserInfo | None:
        key = variant, backend or self._primary.get(variant)
        return self._load(key)[0] if key in self._registrations else None

    def parse(self, item: ScannedFile, *, backend: str | None = None) -> ParseResult:
        language = item.record.language
        variant = item.detection.grammar_variant
        if not variant:
            raise ValueError("scanner record lacks a grammar variant")
        selected = backend or self._primary.get(variant)
        key = variant, selected
        spec = self._registrations.get(key)
        source = item.source
        if spec is None or spec.language != language:
            info = ParserInfo(language=language, variant=variant, backend=selected, availability="unregistered")
            engine = None
        else:
            info, engine = self._load(key)

        status: ParseStatus
        if engine is None:
            code = "GRAMMAR_" + info.availability.upper()
            diagnostic = Diagnostic(file=source.path, language=language, code=code, severity="warning",
                                    message="No usable registered parser for this selection.",
                                    attrs={"variant": variant, "backend": selected})
            syntax = Syntax(None, (diagnostic,))
            status = "unsupported"
        else:
            try:
                syntax = engine.parse(source)
            except Exception:
                syntax = Syntax(None, (issue(source, "PARSER_FAILURE", "Parser failed without usable syntax."),))
            if syntax.recoverable and spec.recovery and backend is None:
                recovered = self.parse(item, backend=spec.recovery)
                if recovered.backend_used is not None:
                    info = recovered.parser
                syntax = Syntax(recovered.payload, (*syntax.diagnostics, *recovered.diagnostics))
            if syntax.payload is None:
                status = "failed"
            else:
                status = "partial" if syntax.diagnostics else "parsed"

        record = FileRecord.model_validate(item.record.model_dump() | {"parseStatus": status})
        return ParseResult(record, info, source, syntax.payload, syntax.diagnostics)
