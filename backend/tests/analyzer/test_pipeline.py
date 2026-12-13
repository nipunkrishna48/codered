import shutil
import subprocess
import sys
import weakref
from pathlib import Path

import pytest

from app.analysis.adapters import AdapterRegistry, ParseOnly
from app.analysis.options import AnalysisOptions
from app.analysis.pipeline import parse_repository
from app.analysis.query import DECLARATIONS, QueryEngine, QueryResource
from app.analysis.syntax import PythonAST


BACKEND = Path(__file__).resolve().parents[2]
FIXTURE = BACKEND / "tests/fixtures/analyzer/parsing"


def test_actual_inventory_and_capabilities(tmp_path):
    root = tmp_path / "copy"
    shutil.copytree(FIXTURE, root)
    first = parse_repository(FIXTURE)
    assert first.model_dump_json() == parse_repository(root).model_dump_json()
    assert [(f.record.path, f.record.language, f.parser.variant, f.backend_used,
             f.record.parseStatus, f.declaration_probe_matches) for f in first.files] == [
        ("Worker.java", "Java", "java", "tree_sitter", "parsed", 1),
        ("broken.py", "Python", "python", "tree_sitter", "partial", 1),
        ("client.js", "JavaScript", "javascript", "tree_sitter", "parsed", 1),
        ("lib.rs", "Rust", "rust", None, "unsupported", None),
        ("main.py", "Python", "python", "python_ast", "parsed", None),
        ("typed.ts", "TypeScript", "typescript", "tree_sitter", "parsed", 1),
        ("view.jsx", "JavaScript", "jsx", "tree_sitter", "parsed", 1),
        ("view.tsx", "TypeScript", "tsx", "tree_sitter", "parsed", 1),
    ]
    assert [(d.file, d.code) for d in first.diagnostics] == [
        ("broken.py", "PY_SYNTAX"), ("broken.py", "TS_MISSING"), ("lib.rs", "GRAMMAR_UNREGISTERED"),
    ]
    for file in first.files:
        caps = {cap.name: cap.status for cap in file.capabilities}
        assert caps.pop("parsing") == {"unsupported": "unsupported", "partial": "partial",
                                       "parsed": "supported"}[file.record.parseStatus]
        assert len(caps) == 6 and set(caps.values()) == {"unsupported"}
        assert file.adapter == ("parse_only" if file.backend_used else None)
        assert not (file.local.nodes or file.local.edges or file.local.facts)
    assert "payload" not in first.model_dump_json() and "return value.length" not in first.model_dump_json()


def test_independent_scan_and_parse_diagnostic_counts(tmp_path):
    (tmp_path / "a.h").write_bytes(b"")
    (tmp_path / "b.py").write_bytes(b"01")
    (tmp_path / "c.rs").write_bytes(b"")
    for limit in (0, 1, 5):
        output = parse_repository(tmp_path, AnalysisOptions(max_diagnostics=limit))
        assert output.diagnostic_counts == {"AMBIGUOUS_LANGUAGE": 1, "PY_SYNTAX": 1, "GRAMMAR_UNREGISTERED": 1}
        assert len(output.diagnostics) == min(3, limit)
        assert output.suppressed_diagnostics == 3 - min(3, limit)


def test_adapter_selection_and_per_file_lifetime(tmp_path):
    sources = []
    trees = []

    class Observer(ParseOnly):
        name = "observed_ast"

        def extract(self, parsed, queries):
            assert all(ref() is None for ref in sources + trees)
            sources.append(weakref.ref(parsed.source))
            trees.append(weakref.ref(parsed.payload))
            return super().extract(parsed, queries)

    adapters = AdapterRegistry()
    adapter = Observer()
    adapters.register("python", "python_ast", adapter)
    with pytest.raises(ValueError, match="duplicate"):
        adapters.register("python", "python_ast", adapter)
    for path, data in [("a.py", b"x = 1"), ("b.py", b"x = 2"), ("c.py", b"x =")]:
        (tmp_path / path).write_bytes(data)
    report = parse_repository(tmp_path, adapters=adapters)
    assert [f.adapter for f in report.files] == ["observed_ast", "observed_ast", "parse_only"]
    assert len(sources) == 2 and all(ref() is None for ref in sources + trees)


def test_adapter_can_use_queries_and_failure_does_not_drop_inventory(tmp_path):
    seen = []

    class Consumer(ParseOnly):
        name = "test_query_consumer"

        def extract(self, parsed, queries):
            group, = queries.run(parsed, DECLARATIONS["jsx"]).matches
            ref, = group.captures["name"]
            seen.append(parsed.source.data[ref.startByte:ref.endByte])
            raise RuntimeError("private adapter exception")

    registry = AdapterRegistry()
    registry.register("jsx", "tree_sitter", Consumer())
    (tmp_path / "a.jsx").write_bytes(b"function Hello() { return <X/> }")
    (tmp_path / "b.py").write_bytes(b"x = 1")
    report = parse_repository(tmp_path, adapters=registry)
    assert [f.record.parseStatus for f in report.files] == ["parsed", "parsed"]
    assert seen == [b"Hello"] and report.diagnostic_counts == {"ADAPTER_FAILURE": 1}
    assert "private adapter exception" not in report.model_dump_json()


def test_query_failure_is_distinct_from_parse_failure(tmp_path, monkeypatch):
    monkeypatch.setitem(DECLARATIONS, "java", QueryResource("absent.scm", ("java",)))
    (tmp_path / "A.java").write_bytes(b"class A {}")
    report = parse_repository(tmp_path, queries=QueryEngine())
    assert report.files[0].record.parseStatus == "parsed"
    assert report.files[0].declaration_probe_matches is None
    assert report.diagnostic_counts == {"QUERY_RESOURCE": 1}


def test_unexpected_primary_failure_does_not_trigger_recovery(tmp_path, monkeypatch):
    def fail(source):
        raise RecursionError("sensitive syntax fragment")

    monkeypatch.setattr(PythonAST, "parse", staticmethod(fail))
    (tmp_path / "a.py").write_bytes(b"x=1")
    (tmp_path / "b.ts").write_bytes(b"const x = 2")
    report = parse_repository(tmp_path)
    failed, ok = report.files
    assert failed.backend_used == "python_ast" and failed.record.parseStatus == "failed"
    assert failed.parser.availability == "available" and failed.adapter is None
    assert ok.record.parseStatus == "parsed"
    assert report.diagnostic_counts == {"PARSER_FAILURE": 1}


def test_absent_optional_wheel_preserves_primary_and_siblings(tmp_path, monkeypatch):
    from app.analysis import syntax

    original = syntax.import_module

    def no_wheel(name):
        if name == "tree_sitter_python":
            raise ModuleNotFoundError(name)
        return original(name)

    monkeypatch.setattr(syntax, "import_module", no_wheel)
    (tmp_path / "a.py").write_bytes(b"def x(:")
    (tmp_path / "b.py").write_bytes(b"x = 1")
    (tmp_path / "c.js").write_bytes(b"let y = 2")
    report = parse_repository(tmp_path)
    assert [file.record.parseStatus for file in report.files] == ["failed", "parsed", "parsed"]
    assert report.files[0].backend_used == "python_ast"
    assert report.diagnostic_counts == {"PY_SYNTAX": 1, "GRAMMAR_UNAVAILABLE": 1}
    assert report.diagnostics[-1].attrs == {"variant": "python", "backend": "tree_sitter"}


def test_isolated_imports_and_single_read_offline_pipeline(tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(FIXTURE, root)
    (root / "main.py").write_text("open('executed', 'w')\n")
    before = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in root.iterdir()}
    # The analyzer environment is trusted; target is cwd but is NOT an import root.
    script = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
names = set(sys.argv[2:])
opened = []
def guard(event, args):
    if event in {'os.mkdir', 'os.remove', 'os.rename', 'os.system', 'subprocess.Popen',
                 'socket.connect', 'socket.__new__', 'sqlite3.connect'}:
        raise AssertionError(event)
    if event == 'import' and args[0] in {'app.config', 'app.database', 'app.main', 'fastapi', 'networkx'}:
        raise AssertionError(args[0])
    if event == 'open':
        path, _, flags = args
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
            raise AssertionError('write')
        if isinstance(path, str) and path in names:
            opened.append(path)
        elif isinstance(path, str) and path and Path(path).is_absolute() and Path.cwd() in Path(path).parents:
            raise AssertionError('reopen by absolute path')
    if event == 'exec' and args[0].co_filename in names | {''}:
        raise AssertionError('executed target')
sys.addaudithook(guard)
from app.analysis.pipeline import parse_repository
from app.analysis.parsers import ParserRegistry
registry = ParserRegistry.core()
assert not opened and not any(k.startswith('tree_sitter') for k in sys.modules)
report = parse_repository(Path('.'), parsers=registry)
assert sorted(opened) == sorted(names)
assert report.diagnostic_counts == {'PY_SYNTAX': 1, 'TS_MISSING': 1, 'GRAMMAR_UNREGISTERED': 1}
"""
    subprocess.run([sys.executable, "-I", "-B", "-c", script, str(BACKEND), *before], cwd=root, check=True)
    assert {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in root.iterdir()} == before
