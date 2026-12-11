from importlib.resources import files

import pytest
import tree_sitter

from app.analysis import query
from app.analysis.parsers import ParserRegistry
from app.analysis.query import DECLARATIONS, RECOVERED_DEFINITIONS, SITE_QUERIES, QueryEngine, QueryResource
from app.analysis.scanner import scan_repository


def parsed(root, path, source, backend="tree_sitter"):
    (root / path).write_bytes(source)
    with scan_repository(root) as scan:
        return ParserRegistry.core().parse(next(scan.files), backend=backend)


@pytest.mark.parametrize("path,decls", [
    ("f.py", ["def café(): pass", "def second(): pass"]),
    ("f.js", ["function café() {}", "function second() {}"]),
    ("f.jsx", ["function café() { return <X/> }", "function second() {}"]),
    ("f.ts", ["function café(): number { return 1 }", "function second() {}"]),
    ("f.tsx", ["function café() { return <X/> }", "function second() {}"]),
    ("A.java", ["int café() { return 1; }", "void second() {}"]),
])
def test_shipped_query_grouping_outside_analyzer_cwd(tmp_path, monkeypatch, path, decls):
    monkeypatch.chdir(tmp_path)
    text = "\r\n".join(decls)
    if path.endswith(".java"):
        text = "class A {\r\n" + text + "\r\n}"
    raw = text.encode()
    result = parsed(tmp_path, path, raw)
    assert result.record.parseStatus == "parsed"
    groups = QueryEngine().run(result, DECLARATIONS[result.parser.variant])
    assert not groups.diagnostics
    found = {}
    for match in groups.matches:
        assert match.pattern_index == 0 and set(match.captures) == {"name", "definition"}
        name, = match.captures["name"]
        definition, = match.captures["definition"]
        found[raw[name.startByte:name.endByte].decode()] = raw[definition.startByte:definition.endByte].decode()
    assert found == dict(zip(["café", "second"], decls, strict=True))


def test_every_declared_query_resource_is_shipped_and_nonempty():
    resources = {*DECLARATIONS.values(), RECOVERED_DEFINITIONS, *SITE_QUERIES.values()}
    expected = {resource.filename for resource in resources}
    root = files("app.analysis").joinpath("queries")
    assert {entry.name for entry in root.iterdir() if entry.name.endswith(".scm")} == expected
    for filename in sorted(expected):
        assert root.joinpath(filename).read_bytes().strip(), filename


def test_query_cache_and_isolated_cursors(tmp_path, monkeypatch):
    result = parsed(tmp_path, "f.ts", b"function f() {}")
    engine = QueryEngine()
    original_query, original_cursor = tree_sitter.Query, tree_sitter.QueryCursor
    compiled, cursors = [], []

    def compile_query(*args):
        compiled.append(original_query(*args))
        return compiled[-1]

    def cursor(*args, **kwargs):
        cursors.append(original_cursor(*args, **kwargs))
        return cursors[-1]

    monkeypatch.setattr(tree_sitter, "Query", compile_query)
    monkeypatch.setattr(tree_sitter, "QueryCursor", cursor)
    for _ in range(2):
        assert engine.run(result, DECLARATIONS["typescript"]).matches
    assert len(compiled) == 1 and len(cursors) == 2 and cursors[0] is not cursors[1]


def test_missing_invalid_and_wrong_variant_resources(tmp_path, monkeypatch):
    result = parsed(tmp_path, "f.js", b"function f() {}")
    engine = QueryEngine()
    assert engine.run(result, DECLARATIONS["java"]).diagnostics[0].code == "QUERY_GRAMMAR"
    assert engine.run(result, QueryResource("absent.scm", ("javascript",))).diagnostics[0].code == "QUERY_RESOURCE"
    monkeypatch.setattr(query, "files", lambda package: tmp_path)
    (tmp_path / "queries").mkdir()
    (tmp_path / "queries/ecma.scm").write_text("(invalid_kind) @name")
    assert engine.run(result, DECLARATIONS["javascript"]).diagnostics[0].code == "QUERY_INVALID"
    with pytest.raises(ValueError):
        QueryResource("../anything.scm", ("javascript",))


def test_probe_requires_native_tree_and_reports_match_overflow(tmp_path):
    engine = QueryEngine()
    ast_result = parsed(tmp_path, "example.py", b"x = 1", backend="python_ast")
    assert engine.run(ast_result, DECLARATIONS["python"]).diagnostics[0].code == "QUERY_BACKEND"
    (tmp_path / "example.py").unlink()
    result = parsed(tmp_path, "f.js", b"function f() {}\n" * 260)
    limited = engine.run(result, DECLARATIONS["javascript"])
    assert not limited.matches and limited.diagnostics[0].code == "QUERY_LIMIT"
