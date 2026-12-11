import ast
import codecs
from concurrent.futures import ThreadPoolExecutor
from importlib.metadata import version
from platform import python_version

import pytest
import tree_sitter

from app.analysis.languages import detect_language
from app.analysis.parsers import ParserRegistry
from app.analysis.scanner import ScannedFile
from app.analysis.source import SourceBytes
from app.analysis.syntax import PythonAST, PythonSyntax


def scanned(path, data):
    source = SourceBytes(path, data)
    label = detect_language(path)
    return ScannedFile(source.record(label.language, "pending"), label, source)


@pytest.mark.parametrize("path,variant,package", [
    ("f.py", "python", "python"), ("a.js", "javascript", "javascript"),
    ("a.jsx", "jsx", "javascript"), ("a.ts", "typescript", "typescript"),
    ("a.tsx", "tsx", "typescript"), ("A.java", "java", "java"),
])
def test_core_registration_and_empty_trees(path, variant, package):
    registry = ParserRegistry.core()
    assert (variant, "tree_sitter") in registry.registered()
    info = registry.availability(variant, "tree_sitter")
    assert info.availability == "available"
    assert info.grammar_version == version("tree-sitter-" + package)
    assert info.backend_version == version("tree-sitter")
    assert tree_sitter.MIN_COMPATIBLE_LANGUAGE_VERSION <= info.abi <= tree_sitter.LANGUAGE_VERSION
    item = scanned(path, b"")
    parsed = registry.parse(item, backend="tree_sitter")
    assert parsed.record.parseStatus == "parsed" and item.record.parseStatus == "pending"
    assert parsed.parser == info and parsed.payload.root_node.text == b""
    assert parsed.source is item.source and not parsed.diagnostics


def test_registration_is_lazy_explicit_and_cached():
    registry = ParserRegistry()
    calls = []

    def load():
        calls.append(1)
        return PythonAST()

    registry.register("Python", "python", "alternate", load)
    assert calls == []
    assert registry.availability("python").backend == "alternate"
    assert registry.parse(scanned("f.py", b"x = 1")).backend_used == "alternate"
    assert calls == [1] and registry.availability("rust") is None
    with pytest.raises(ValueError, match="duplicate"):
        registry.register("Python", "python", "alternate", load)
    with pytest.raises(ValueError, match="another language"):
        registry.register("Rust", "python", "other", load)


def test_incompatible_installed_abi_and_missing_grammar(monkeypatch):
    monkeypatch.setattr(tree_sitter, "MIN_COMPATIBLE_LANGUAGE_VERSION", 999)
    registry = ParserRegistry.core()
    rejected = registry.parse(scanned("x.java", b"class X {}"))
    assert rejected.parser.availability == "incompatible" and rejected.backend_used is None
    assert rejected.record.parseStatus == "unsupported" and rejected.payload is None
    assert rejected.diagnostics[0].code == "GRAMMAR_INCOMPATIBLE"

    def unavailable():
        raise ModuleNotFoundError("private-system-path")

    registry.register("Rust", "rust", "missing", unavailable)
    missing = registry.parse(scanned("f.rs", b""))
    assert missing.parser.availability == "unavailable"
    assert missing.diagnostics[0].code == "GRAMMAR_UNAVAILABLE"
    assert "private-system-path" not in missing.diagnostics[0].model_dump_json()
    assert registry.parse(scanned("f.py", b"x = 1")).backend_used == "python_ast"


def test_fresh_native_parser_per_concurrent_parse(monkeypatch):
    registry = ParserRegistry.core()
    registry.availability("javascript")
    original = tree_sitter.Parser
    parsers = []

    def constructor(language):
        parser = original(language)
        parsers.append(parser)
        return parser

    monkeypatch.setattr(tree_sitter, "Parser", constructor)
    inputs = [scanned("x.js", f"let value = {n};".encode()) for n in range(8)]
    with ThreadPoolExecutor(max_workers=4) as workers:
        results = list(workers.map(registry.parse, inputs))
    assert len(set(map(id, parsers))) == len(inputs)
    assert [r.payload.root_node.text for r in results] == [i.source.data for i in inputs]


def test_ast_primary_spans_nested_async_and_decorated_declarations():
    raw = codecs.BOM_UTF8 + ("é = 'λ'; x = 7\r\n@decorate\r\nasync def outer():\r\n"
                             "    def inner():\r\n        pass\r\n    return inner\r\n").encode()
    result = ParserRegistry.core().parse(scanned("nested.py", raw))
    assert result.record.parseStatus == "parsed" and result.backend_used == "python_ast"
    assert result.parser.backend_version == result.parser.grammar_version == python_version()
    syntax = result.payload
    assert isinstance(syntax, PythonSyntax)
    first, second, outer = syntax.tree.body
    assert isinstance(outer, ast.AsyncFunctionDef) and isinstance(outer.body[0], ast.FunctionDef)
    assert outer.body[0].name == "inner"
    for node, literal in [(first.targets[0], "é"), (first.value, "'λ'"), (second, "x = 7"),
                          (outer.decorator_list[0], "decorate")]:
        ref = syntax.span(node)
        assert raw[ref.startByte:ref.endByte] == literal.encode()
    assert syntax.span(outer).startLine == 3 and syntax.span(outer).endLine == 6
    assert result.source.data is raw and not result.recovery_regions


def test_ast_coordinates_after_bare_cr_follow_m0_line_policy():
    result = ParserRegistry.core().parse(scanned("f.py", b"x=1\ry=2\r"))
    ref = result.payload.span(result.payload.tree.body[1])
    assert (ref.startLine, ref.startByte, ref.endByte) == (1, 4, 7)


def test_ast_receives_scanned_bytes_including_bom_and_cookie(monkeypatch):
    raw = codecs.BOM_UTF8 + b"# coding: utf-8\r\nx = '\xce\xbb'\r\n"
    original = ast.parse
    inputs = []

    def observed(source, *, filename):
        inputs.append(source)
        return original(source, filename=filename)

    monkeypatch.setattr(ast, "parse", observed)
    result = ParserRegistry.core().parse(scanned("bom.py", raw))
    assert result.record.parseStatus == "parsed" and inputs[0] is raw
    assert result.payload.span(result.payload.tree.body[0]).startByte == raw.index(b"x =")


@pytest.mark.parametrize("data,expected", [
    (b"def f(:\r\n pass\r\n", ["PY_SYNTAX", "TS_MISSING"]),
    (b"x =\n", ["PY_SYNTAX", "TS_ERROR"]),
    (b"01\n", ["PY_SYNTAX"]),  # Tree-sitter accepts this; current Python does not.
])
def test_recovery_keeps_primary_failure_even_if_secondary_tree_is_clean(data, expected):
    item = scanned("bad.py", data)
    registry = ParserRegistry.core()
    result = registry.parse(item)
    assert result.backend_used == "tree_sitter" and result.record.parseStatus == "partial"
    assert isinstance(result.payload, tree_sitter.Tree)
    assert result.source is item.source
    assert [d.code for d in result.diagnostics] == expected
    assert result.recovery_regions
    primary_only = registry.parse(item, backend="python_ast")
    assert primary_only.record.parseStatus == "failed" and primary_only.backend_used == "python_ast"


def test_missing_recovery_and_unexpected_parser_error():
    registry = ParserRegistry()
    registry.register("Python", "python", "python_ast", PythonAST, recovery="tree_sitter")
    failed = registry.parse(scanned("bad.py", b"x ="))
    assert failed.payload is None and failed.record.parseStatus == "failed"
    assert failed.backend_used == "python_ast"
    assert [d.code for d in failed.diagnostics] == ["PY_SYNTAX", "GRAMMAR_UNREGISTERED"]

    class Broken(PythonAST):
        def parse(self, source):
            raise RuntimeError("secret input text")

    registry.register("Python", "python", "broken", Broken)
    failed = registry.parse(scanned("ok.py", b"x = 2"), backend="broken")
    assert failed.record.parseStatus == "failed"
    assert [d.code for d in failed.diagnostics] == ["PARSER_FAILURE"]
    assert "secret input" not in str(failed.diagnostics)


def test_incompatible_encoding_cookie_is_not_used_to_reinterpret_bytes():
    data = b"#!/bin/python\n# coding: latin1\ns = '\xce\xbb'\n"
    result = ParserRegistry.core().parse(scanned("enc.py", data))
    assert result.record.parseStatus == "failed" and result.backend_used == "python_ast"
    assert result.diagnostics[0].code == "PY_ENCODING"
    assert result.diagnostics[0].source.startLine == 2


def test_missing_token_and_error_ranges_over_original_bytes():
    registry = ParserRegistry.core()
    data = "class A { int λ }".encode()
    result = registry.parse(scanned("A.java", data))
    diag, = result.diagnostics
    assert diag.code == "TS_MISSING" and result.record.parseStatus == "partial"
    assert diag.source.startByte == diag.source.endByte == data.index(b" }")
    data = "function ok() {}\r\nconst é = ;".encode()
    result = registry.parse(scanned("bad.js", data))
    diag, = result.diagnostics
    assert diag.code == "TS_ERROR" and data[diag.source.startByte:diag.source.endByte] == b"="
    assert result.payload.root_node.named_children[0].has_error is False


def test_overflow_marks_entire_file_unreliable():
    data = b"let x = ;\n" * 80
    result = ParserRegistry.core().parse(scanned("broken.js", data))
    assert result.record.parseStatus == "partial" and len(result.diagnostics) == 17
    assert result.diagnostics[-1].code == "SYNTAX_REGION_LIMIT"
    assert result.recovery_regions[-1] == result.source.span(0, len(data))
