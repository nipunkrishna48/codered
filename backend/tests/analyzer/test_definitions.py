"""Manually labeled definition fixtures: expectations are read from the fixture
sources by hand (see comments), never generated from the extractor."""

import os
import shutil
from collections import Counter
from pathlib import Path

import pytest

from app.analysis.pipeline import analyze_repository_indexed
from app.analysis.options import AnalysisOptions
from app.analysis.validation import validate_artifact

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/analyzer/definitions"


def expected_labels():
    """(path, kind, qualifiedName, signature) for every intended definition entity.

    Hand-derived from the fixture sources. Excludes FILE nodes.
    """
    P = "python_sample.py"
    labels = [
        (P, "MODULE", "python_sample", ""),
        (P, "VARIABLE", "python_sample.COUNT", ""),
        (P, "VARIABLE", "python_sample.label", ""),
        (P, "VARIABLE", "python_sample.items", ""),  # assigned twice, declared once
        (P, "FUNCTION", "python_sample.helper", "helper()"),
        (P, "FUNCTION", "python_sample.fetch", "fetch(url, timeout, *args, key, **opts)"),
        (P, "FUNCTION", "python_sample.outer", "outer()"),
        (P, "FUNCTION", "python_sample.outer.helper", "helper()"),
        (P, "VARIABLE", "python_sample.outer.value", ""),  # assigned twice, declared once
        (P, "CLASS", "python_sample.Greeter", ""),
        (P, "FIELD", "python_sample.Greeter.species", ""),
        (P, "FIELD", "python_sample.Greeter.kind", ""),
        (P, "METHOD", "python_sample.Greeter.__init__", "__init__(self, name)"),
        (P, "FIELD", "python_sample.Greeter.name", ""),  # self.name in __init__
        (P, "FIELD", "python_sample.Greeter.tags", ""),  # self.tags in __init__
        (P, "METHOD", "python_sample.Greeter.helper", "helper(self, punct)"),
        (P, "METHOD", "python_sample.Greeter.greet", "greet(self)"),
        (P, "METHOD", "python_sample.Greeter.shout", "shout(self)"),
        (P, "CLASS", "python_sample.Other", ""),
        (P, "METHOD", "python_sample.Other.helper", "helper(self)"),
        (P, "FUNCTION", "python_sample.decorated", "decorated()"),
    ]
    for qualified in [
        "python_sample.fetch.url", "python_sample.fetch.timeout", "python_sample.fetch.args",
        "python_sample.fetch.key", "python_sample.fetch.opts",
        "python_sample.Greeter.__init__.self", "python_sample.Greeter.__init__.name",
        "python_sample.Greeter.helper.self", "python_sample.Greeter.helper.punct",
        "python_sample.Greeter.greet.self", "python_sample.Greeter.shout.self",
        "python_sample.Other.helper.self",
    ]:
        labels.append((P, "PARAMETER", qualified, ""))
    labels += [
        ("python_other.py", "MODULE", "python_other", ""),
        ("python_other.py", "FUNCTION", "python_other.helper", "helper()"),
        ("python_other.py", "FUNCTION", "python_other.top_async", "top_async()"),
        ("recoverable.py", "MODULE", "recoverable", ""),
        ("recoverable.py", "FUNCTION", "recoverable.first", ""),
        ("recoverable.py", "FUNCTION", "recoverable.second", ""),
    ]
    J = "app.js"
    labels += [
        (J, "FUNCTION", "greet", "greet(name)"),
        (J, "FUNCTION", "arrow", "arrow(a, b)"),
        (J, "VARIABLE", "arrow.local", ""),
        (J, "FUNCTION", "namedExpr", "namedExpr(x)"),
        (J, "FUNCTION", "anonFn", "anonFn(y)"),
        (J, "VARIABLE", "plain", ""),
        (J, "CLASS", "Widget", ""),
        (J, "FIELD", "Widget.count", ""),
        (J, "FIELD", "Widget.kind", ""),
        (J, "METHOD", "Widget.handler", "handler()"),
        (J, "METHOD", "Widget.constructor", "constructor(name)"),
        (J, "METHOD", "Widget.load", "load(id)"),
        (J, "METHOD", "Widget.create", "create()"),
        (J, "METHOD", "Widget.items", "items()"),
        (J, "METHOD", "Widget.size", "size()"),
        (J, "VARIABLE", "obj", ""),
        (J, "METHOD", "obj.method", "method(a)"),
        (J, "METHOD", "obj.arrowProp", "arrowProp(b)"),
        (J, "FUNCTION", "outer", "outer()"),
        (J, "FUNCTION", "outer.innerFn", "innerFn()"),
        (J, "FUNCTION", "outer.innerArrow", "innerArrow()"),
        (J, "VARIABLE", "outer.v", ""),
        (J, "FUNCTION", "main", "main()"),
    ]
    for qualified in ["greet.name", "arrow.a", "arrow.b", "namedExpr.x", "anonFn.y",
                      "Widget.constructor.name", "Widget.load.id", "obj.method.a", "obj.arrowProp.b"]:
        labels.append((J, "PARAMETER", qualified, ""))
    labels += [
        ("view.jsx", "FUNCTION", "Label", "Label()"),
        ("view.jsx", "FUNCTION", "Chip", "Chip(props)"),
        ("view.jsx", "PARAMETER", "Chip.props", ""),
    ]
    T = "model.ts"
    labels += [
        (T, "INTERFACE", "Shape", ""),
        (T, "METHOD", "Shape.area", "area()"),
        (T, "FIELD", "Shape.kind", ""),
        (T, "TYPE", "Alias", ""),
        (T, "TYPE", "Dir", ""),
        (T, "CONSTANT", "Dir.Up", ""),
        (T, "CONSTANT", "Dir.Down", ""),
        (T, "FUNCTION", "pick", "pick(a:string)"),
        (T, "FUNCTION", "pick", "pick(a:number)"),
        (T, "FUNCTION", "pick", "pick(a:string | number)"),
        (T, "CLASS", "Impl", ""),
        (T, "FIELD", "Impl.kind", ""),
        (T, "FIELD", "Impl.secret", ""),
        (T, "METHOD", "Impl.area", "area()"),
        (T, "METHOD", "Impl.area", "area(prefix:string)"),
        (T, "METHOD", "Impl.area", "area(prefix?:string)"),
        (T, "FUNCTION", "fn", "fn(a:number, b?:string, *rest:number[])"),
        (T, "PARAMETER", "pick.a", ""),
        (T, "PARAMETER", "pick.a", ""),
        (T, "PARAMETER", "pick.a", ""),
        (T, "PARAMETER", "Impl.area.prefix", ""),
        (T, "PARAMETER", "Impl.area.prefix", ""),
        (T, "PARAMETER", "fn.a", ""),
        (T, "PARAMETER", "fn.b", ""),
        (T, "PARAMETER", "fn.rest", ""),
        ("view.tsx", "INTERFACE", "Props", ""),
        ("view.tsx", "FIELD", "Props.text", ""),
        ("view.tsx", "FUNCTION", "Banner", "Banner(props:Props)"),
        ("view.tsx", "PARAMETER", "Banner.props", ""),
    ]
    W = "Worker.java"
    labels += [
        (W, "PACKAGE", "com.example", ""),
        (W, "CLASS", "com.example.Worker", ""),
        (W, "FIELD", "com.example.Worker.MAX", ""),
        (W, "FIELD", "com.example.Worker.name", ""),
        (W, "FIELD", "com.example.Worker.values", ""),
        (W, "METHOD", "com.example.Worker.Worker", "Worker()"),
        (W, "METHOD", "com.example.Worker.Worker", "Worker(String)"),
        (W, "PARAMETER", "com.example.Worker.Worker.name", ""),
        (W, "VARIABLE", "com.example.Worker.Worker.local", ""),
        (W, "METHOD", "com.example.Worker.count", "count(int)"),
        (W, "PARAMETER", "com.example.Worker.count.x", ""),
        (W, "VARIABLE", "com.example.Worker.count.y", ""),
        (W, "METHOD", "com.example.Worker.count", "count(String)"),
        (W, "PARAMETER", "com.example.Worker.count.s", ""),
        (W, "METHOD", "com.example.Worker.run", "run()"),
        (W, "CLASS", "com.example.Worker.Inner", ""),
        (W, "METHOD", "com.example.Worker.Inner.m", "m()"),
        (W, "INTERFACE", "com.example.Worker.Callback", ""),
        (W, "METHOD", "com.example.Worker.Callback.onDone", "onDone(long)"),
        (W, "PARAMETER", "com.example.Worker.Callback.onDone.id", ""),
    ]
    S = "Shape.java"
    labels += [
        (S, "PACKAGE", "com.example", ""),
        (S, "CLASS", "com.example.Shape", ""),
        (S, "CONSTANT", "com.example.Shape.CIRCLE", ""),
        (S, "CONSTANT", "com.example.Shape.SQUARE", ""),
        (S, "CLASS", "com.example.Point", ""),
        (S, "FIELD", "com.example.Point.x", ""),
        (S, "FIELD", "com.example.Point.y", ""),
        (S, "METHOD", "com.example.Point.m", "m()"),
        (S, "INTERFACE", "com.example.Drawable", ""),
        (S, "METHOD", "com.example.Drawable.draw", "draw()"),
    ]
    return labels


@pytest.fixture(scope="module")
def result():
    return analyze_repository_indexed(FIXTURE, AnalysisOptions(resolve_relationships=False))


@pytest.fixture(scope="module")
def extracted(result):
    return Counter(
        (n.source.file, n.type, n.qualifiedName, n.attrs.signature or "")
        for n in result.bundle.nodes if n.type != "FILE"
    )


def test_labeled_precision_and_recall(result, extracted):
    expected = Counter(expected_labels())
    matched = sum((expected & extracted).values())
    precision = matched / max(1, sum(extracted.values()))
    recall = matched / max(1, sum(expected.values()))
    assert precision == recall == 1.0, (expected - extracted, extracted - expected)


def test_bundle_shape_and_validation(result):
    bundle = result.bundle
    sources = {f.path: (FIXTURE / f.path).read_bytes() for f in bundle.files}
    validate_artifact(bundle, sources)
    assert {f.kind for f in bundle.facts} <= {"CALL_SITE", "IMPORT_SITE", "DECORATOR", "ANNOTATION", "LITERAL"}
    assert {e.type for e in bundle.edges} == {"CONTAINS"}
    assert len({n.id for n in bundle.nodes}) == len(bundle.nodes)
    files = {f.path: f for f in bundle.files}
    assert files["native.rs"].parseStatus == "unsupported"
    assert files["recoverable.py"].parseStatus == "partial"
    assert all(f.parseStatus == "parsed" for path, f in files.items()
               if path not in {"native.rs", "recoverable.py"})
    # Capabilities: definitions real, later milestones still unsupported.
    level = {(c.language, c.name): c.status for c in bundle.capabilities if c.file is None}
    assert level[("Python", "definitions")] == "supported"
    assert level[("JavaScript", "definitions")] == "partial"
    assert level[("TypeScript", "definitions")] == "partial"
    assert level[("Java", "definitions")] == "partial"
    assert level[("Rust", "definitions")] == "unsupported"
    assert level[("Rust", "parsing")] == "unsupported"
    assert all(level[(lang, name)] == "unsupported"
               for lang in bundle.languages
               for name in ("callResolution", "controlFlow", "dataFlow"))
    overrides = {(c.file, c.name): c.status for c in bundle.capabilities if c.file}
    assert overrides.get(("recoverable.py", "definitions")) == "partial"
    assert overrides.get(("recoverable.py", "parsing")) == "partial"


def test_lexical_ownership(result):
    index = result.index
    def only(qualified):
        nodes = index.by_qualified_name(qualified)
        assert len(nodes) == 1, qualified
        return nodes[0]

    assert index.parent_of(only("python_sample.Greeter.helper").id).qualifiedName == "python_sample.Greeter"
    assert index.parent_of(only("python_sample.outer.helper").id).qualifiedName == "python_sample.outer"
    assert index.parent_of(only("python_sample.Greeter.name").id).qualifiedName == "python_sample.Greeter"
    counts = index.by_qualified_name("com.example.Worker.count")
    assert len(counts) == 2 and all(index.parent_of(n.id).qualifiedName == "com.example.Worker" for n in counts)
    assert index.parent_of(only("obj.method").id).qualifiedName == "obj"
    assert index.parent_of(only("Widget.handler").id).qualifiedName == "Widget"
    assert index.parent_of(only("com.example.Shape.CIRCLE").id).qualifiedName == "com.example.Shape"
    assert index.scope_of(only("python_sample.Greeter.helper").id)[:2] == ("python_sample.py", "python_sample")
    # FILE -> MODULE -> declarations for Python; FILE -> PACKAGE -> types for Java.
    module = only("python_sample")
    assert index.parent_of(module.id).type == "FILE"
    package_nodes = [n for n in index.by_file("Worker.java") if n.type == "PACKAGE"]
    assert len(package_nodes) == 1
    assert index.parent_of(package_nodes[0].id).type == "FILE"


def test_distinct_identities(result):
    index = result.index
    helpers = index.by_name("helper")
    assert len(index.by_name("helper")) >= 5  # module x2 files, outer, Greeter, Other
    assert len({n.id for n in helpers}) == len(helpers)
    counts = index.by_qualified_name("com.example.Worker.count")
    assert len({n.id for n in counts}) == 2
    assert {n.attrs.signature for n in counts} == {"count(int)", "count(String)"}
    ctors = {n.attrs.signature for n in index.by_qualified_name("com.example.Worker.Worker")}
    assert ctors == {"Worker()", "Worker(String)"}
    picks = index.by_qualified_name("pick")
    assert len(picks) == 3 and len({n.id for n in picks}) == 3
    areas = index.by_qualified_name("Impl.area")
    assert len(areas) == 3 and len({n.id for n in areas}) == 3


def test_exact_source_evidence(result):
    index = result.index
    def slice_of(qualified, signature=None):
        nodes = index.by_qualified_name(qualified)
        if signature:
            nodes = [n for n in nodes if n.attrs.signature == signature]
        assert len(nodes) == 1, (qualified, signature)
        node = nodes[0]
        data = (FIXTURE / node.source.file).read_bytes()
        return data[node.source.startByte:node.source.endByte]

    # Python declaration spans start at `def`, excluding decorators (documented).
    assert slice_of("python_sample.decorated").startswith(b"def decorated")
    assert slice_of("python_sample.fetch").startswith(b"async def fetch")
    assert slice_of("python_sample.Greeter.helper").startswith(b"def helper(self")
    param = slice_of("python_sample.fetch.url")
    assert param == b"url"
    assert slice_of("com.example.Worker.count", "count(String)").startswith(
        b"public long count(String s)")
    assert slice_of("arrow").startswith(b"(a, b)")
    assert slice_of("Widget.load").startswith(b"async load(id)")
    assert index.by_name("broken") == []  # damaged recovered declaration not fabricated
    assert len(index.by_name("first")) == 1 and len(index.by_name("second")) == 1


def test_symbol_index_queries(result):
    index = result.index
    assert len(index) == len(result.bundle.nodes)
    assert {n.id for n in index.by_signature("count(String)")} == {
        n.id for n in index.by_qualified_name("com.example.Worker.count")
        if n.attrs.signature == "count(String)"}
    assert len(index.by_name("helper")) == len(index.find(name="helper"))
    assert len(index.by_language("Python")) == len(index.find(language="Python"))
    java = index.by_module("com.example")
    assert java and all(n.source.file in {"Worker.java", "Shape.java"} for n in java)
    worker_file = next(n for n in result.bundle.nodes if n.type == "FILE" and n.name == "Worker.java")
    assert {n.type for n in index.children_of(worker_file.id)} == {"PACKAGE"}
    assert len(index.by_scope(index.scope_of(index.by_qualified_name("python_sample.Greeter.helper")[0].id))) >= 1
    ids = [n.id for n in index.by_name("helper")]
    assert ids == sorted(ids)  # deterministic candidate ordering


def _copy_fixture(tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(FIXTURE, root)
    return root


def test_determinism_whitespace_and_snapshot(tmp_path):
    first = analyze_repository_indexed(FIXTURE)
    root = _copy_fixture(tmp_path)
    assert analyze_repository_indexed(root).bundle.model_dump_json() == first.bundle.model_dump_json()
    # Whitespace-only edit: identities of unambiguous declarations survive.
    target = root / "python_sample.py"
    target.write_bytes(b"\n\n" + target.read_bytes())
    js = root / "app.js"
    js.write_bytes(b"\n" + js.read_bytes())
    changed = analyze_repository_indexed(root)
    assert changed.bundle.snapshotId != first.bundle.snapshotId
    before = {(n.type, n.qualifiedName, n.attrs.signature or ""): n.id
              for n in first.bundle.nodes if n.type != "FILE"}
    after = {(n.type, n.qualifiedName, n.attrs.signature or ""): n.id
             for n in changed.bundle.nodes if n.type != "FILE"}
    stable = {key for key in before if key in after and before[key] == after[key]}
    assert len(stable) >= 100  # nearly all labeled declarations keep identity


def test_no_rereads_execution_or_mutation(tmp_path, monkeypatch):
    root = _copy_fixture(tmp_path)
    before = {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in sorted(root.iterdir())}
    original_open = os.open
    opened = []

    def observed(name, flags, *args, **kwargs):
        assert flags & os.O_ACCMODE == os.O_RDONLY
        opened.append(name)
        return original_open(name, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", observed)
    result = analyze_repository_indexed(root)
    names = [n for n in opened if isinstance(n, str) and n.endswith((".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".rs"))]
    assert Counter(names) == Counter(before.keys())
    assert {p.name: (p.stat().st_mtime_ns, p.read_bytes()) for p in sorted(root.iterdir())} == before
    assert not (root / "executed").exists()
    assert result.bundle.snapshotId  # analysis completed without executing fixture code


def test_metadata_needed_by_later_milestones(result):
    index = result.index
    worker = index.by_qualified_name("com.example.Worker")[0]
    assert worker.attrs.extensions["interfaces"] == ["Runnable"]
    greet = index.by_qualified_name("python_sample.Greeter.helper")[0]
    fetch = index.by_qualified_name("python_sample.fetch")[0]
    assert fetch.attrs.extensions["async"] is True
    assert index.by_qualified_name("python_sample.decorated")[0].attrs.extensions["decorators"] == ["decorator"]
    assert index.by_qualified_name("greet")[0].attrs.extensions["exported"] is True
    assert index.by_qualified_name("main")[0].attrs.extensions["default"] is True
    assert index.by_qualified_name("Widget.load")[0].attrs.extensions["async"] is True
    assert index.by_qualified_name("Widget.items")[0].attrs.extensions["generator"] is True
    assert index.by_qualified_name("python_sample.Greeter.__init__")[0].attrs.extensions["constructor"] is True
    assert greet.attrs.constructType == "function_definition"
