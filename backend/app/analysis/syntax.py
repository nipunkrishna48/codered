"""Local syntax backends. No repository path is opened or supplied to a compiler."""

from __future__ import annotations

import ast
import codecs
import re
import sys
import warnings
from dataclasses import dataclass
from importlib import import_module
from importlib.metadata import version
from threading import Lock
from typing import TYPE_CHECKING, Protocol

from .contracts import Diagnostic, SourceReference
from .source import SourceBytes

if TYPE_CHECKING:
    from tree_sitter import Tree


def issue(source: SourceBytes, code: str, message: str, region: SourceReference | None = None) -> Diagnostic:
    return Diagnostic(file=source.path, code=code, message=message, severity="warning", source=region)


@dataclass(frozen=True)
class Syntax:
    payload: object | None
    diagnostics: tuple[Diagnostic, ...] = ()
    recoverable: bool = False


class SyntaxBackend(Protocol):
    """A reusable strategy; mutable parser state must be local to each parse."""

    backend_version: str
    grammar_version: str
    abi: int | None

    def parse(self, source: SourceBytes) -> Syntax: ...


@dataclass(frozen=True)
class PythonSyntax:
    tree: ast.Module
    source: SourceBytes
    # AST columns are UTF-8 bytes, excluding the BOM. Python counts bare CR as
    # a line break; M0 counts LF only. Convert through original byte positions.
    line_offsets: list[int]

    def span(self, node: ast.expr | ast.stmt) -> SourceReference:
        if node.end_lineno is None or node.end_col_offset is None:
            raise ValueError("AST node has no end position")
        return self.source.span(self.line_offsets[node.lineno - 1] + node.col_offset,
                                self.line_offsets[node.end_lineno - 1] + node.end_col_offset)


_COOKIE = re.compile(rb"^[ \t\f]*#.*?coding[:=][ \t]*([-_.a-zA-Z0-9]+)")
_WARNINGS_LOCK = Lock()  # catch_warnings uses process-wide filters on Python 3.12.


class PythonAST:
    backend_version = grammar_version = ".".join(map(str, sys.version_info[:3]))
    abi = None

    def parse(self, source: SourceBytes) -> Syntax:
        data = source.data
        bom = len(codecs.BOM_UTF8) if data.startswith(codecs.BOM_UTF8) else 0
        offsets = source.line_starts
        if re.search(rb"\r(?!\n)", data):
            offsets = [0, *(m.end() for m in re.finditer(rb"\r\n?|\n", data))]
        if bom:
            offsets = offsets.copy()
            offsets[0] = bom
        for index, start in enumerate(offsets[:2]):
            stop = offsets[index + 1] if index + 1 < len(offsets) else len(data)
            line = data[start:stop]
            cookie = _COOKIE.match(line)
            if cookie:
                encoding = cookie[1].lower().replace(b"_", b"-")
                if encoding not in (b"utf-8", b"utf8") and not (
                    not bom and encoding in (b"ascii", b"us-ascii") and data.isascii()
                ):
                    return Syntax(None, (issue(source, "PY_ENCODING", "Unsupported Python encoding declaration.",
                                               source.span(start, stop)),))
                break
            if line.strip() and not line.lstrip().startswith(b"#"):
                break
        try:
            # Only the UTF-8 default and the compatible declarations above
            # reach the compiler. Pass the very byte object that M1 hashed.
            with _WARNINGS_LOCK, warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                warnings.simplefilter("ignore", DeprecationWarning)
                # CPython may try to reopen even "<source>" on SyntaxError.
                # The empty filename cannot resolve to a repository entry.
                tree = ast.parse(data, filename="")
        except SyntaxError as exc:
            # Some SyntaxErrors refer to synthesized text (notably f-strings).
            # Cite physical lines conservatively rather than inventing columns.
            first = exc.lineno
            if first and 1 <= first <= len(offsets):
                last = max(first, exc.end_lineno or first)
                stop = offsets[last] if last < len(offsets) else len(data)
                region = source.span(offsets[first - 1], stop)
            else:
                region = source.span(0, len(data))
            diag = issue(source, "PY_SYNTAX", "Python AST rejected the syntax.", region)
            return Syntax(None, (diag,), recoverable=True)
        return Syntax(PythonSyntax(tree, source, offsets))


@dataclass(frozen=True)
class CobolSyntax:
    source: SourceBytes
    text: str


class CobolRegex:
    """Regex-subset COBOL backend (no grammar dependency).

    Covers the structural subset the analyzer needs: PROGRAM-ID programs,
    PROCEDURE DIVISION sections/paragraphs, PERFORM/CALL/GO TO targets and
    COPY copybooks, in both free and fixed source formats. Constructs beyond
    that subset (EXEC CICS/SQL, declaratives) are simply not extracted.
    """

    backend_version = "cobol-regex-1"
    grammar_version = "COBOL-85 regex subset"
    abi = None

    def parse(self, source: SourceBytes) -> Syntax:
        return Syntax(CobolSyntax(source, source.data.decode("utf-8")))


def _tree_errors(tree: Tree, source: SourceBytes) -> tuple[Diagnostic, ...]:
    if not tree.root_node.has_error:
        return ()
    errors = []
    cursor = tree.walk()
    while True:
        node = cursor.node
        if node.is_error or node.is_missing:
            if len(errors) == 16:
                errors.append(issue(source, "SYNTAX_REGION_LIMIT", "Further damage may occur anywhere in the file.",
                                    source.span(0, len(source.data))))
                break
            code = "TS_MISSING" if node.is_missing else "TS_ERROR"
            errors.append(issue(source, code, "Missing syntax." if node.is_missing else "Unrecognized syntax.",
                                source.span(node.start_byte, node.end_byte)))
            # A marked parent already covers everything inside it.
        elif node.has_error and cursor.goto_first_child():
            continue
        while not cursor.goto_next_sibling():
            if not cursor.goto_parent():
                if not errors:
                    errors.append(issue(source, "TS_ROOT_ERROR", "Tree reports an unlocalized syntax error.",
                                        source.span(0, len(source.data))))
                return tuple(errors)
    return tuple(errors)


class TreeSitter:
    def __init__(self, module: str, factory: str):
        from tree_sitter import LANGUAGE_VERSION, MIN_COMPATIBLE_LANGUAGE_VERSION, Language, Parser

        self.language = Language(getattr(import_module(module), factory)())
        self.abi = self.language.abi_version
        if not MIN_COMPATIBLE_LANGUAGE_VERSION <= self.abi <= LANGUAGE_VERSION:
            raise ValueError("incompatible grammar ABI")
        Parser(self.language)  # Verify binding/grammar assignment before advertising availability.
        self.backend_version = version("tree-sitter")
        self.grammar_version = version(module)

    def parse(self, source: SourceBytes) -> Syntax:
        from tree_sitter import Parser

        tree = Parser(self.language).parse(source.data)
        return Syntax(tree, _tree_errors(tree, source))
