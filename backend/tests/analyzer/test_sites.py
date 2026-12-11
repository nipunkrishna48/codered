"""M4 labels are syntactic occurrences in the six source files, not graph targets."""

import json
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from app.analysis.contracts import AnalysisBundle
from app.analysis.export_schema import CONTRACT_DIR
from app.analysis.identity import fact_id
from app.analysis.pipeline import analyze_repository, analyze_repository_indexed
from app.analysis.options import AnalysisOptions
from app.analysis.query import SITE_QUERIES, QueryResource
from app.analysis.validation import validate_artifact


ROOT = Path(__file__).resolve().parents[1] / "fixtures/analyzer/sites"
LABELS = {
    "worker.py": {
        "IMPORT_SITE": ["alpha as a", "beta", "from ..support import work as run", "from . import helpers",
                        "from flags import *", "from nested import task"],
        "CALL_SITE": ['api.register("/example", enabled=True)', "make()", "run(value)", "run(value)",
                      'obj.send(task(café), key="private-fixture-value", *items, **options)', "task(café)"],
        "DECORATOR": ['api.register("/example", enabled=True)'],
        "LITERAL": ['"/example"', "True", '"private-fixture-value"'],
    },
    "client.js": {
        "IMPORT_SITE": ['import api, {send as push} from "./api.js";', 'import * as util from "util";',
                        'import "./init";', 'export {other as renamed} from "./other";',
                        'require("fs")', 'import("./lazy")'],
        "CALL_SITE": ['require("fs")', "api.send(push(x), ...x)", "push(x)", "new Widget(3)", 'import("./lazy")'],
        "LITERAL": ['"fs"', "3", '"./lazy"'],
    },
    "component.jsx": {"CALL_SITE": ['props.format("private-fixture-value")'], "LITERAL": ['"private-fixture-value"']},
    "typed.ts": {
        "IMPORT_SITE": ['import type Base from "./types";', 'import {type Shape as S, make} from "./factory";'],
        "CALL_SITE": ['plugin("private-fixture-value")', "service.tag(2)", "make(x)"],
        "DECORATOR": ['@plugin("private-fixture-value")', "@service.tag(2)"],
        "LITERAL": ['"private-fixture-value"', "2"],
    },
    "view.tsx": {"CALL_SITE": ["render(p)"]},
    "Worker.java": {
        "IMPORT_SITE": ["import a.b.Job;", "import static a.b.Util.*;"],
        "CALL_SITE": ["run(x)", "service.run(new Job(2))", "new Job(2)", "service.run(x)", "this(1);", "super();"],
        "ANNOTATION": ["@Marker", '@meta.Label(value="private-fixture-value", enabled=true)', "@Input"],
        "LITERAL": ['"private-fixture-value"', "true", "2", "1"],
    },
}


@pytest.fixture(scope="module")
def result():
    return analyze_repository_indexed(ROOT, AnalysisOptions(resolve_relationships=False))


def contents(ref):
    return (ROOT / ref.file).read_bytes()[ref.startByte:ref.endByte].decode()


def test_original_bytes_match_manual_multiset(result):
    expected = Counter((path, kind, text) for path, kinds in LABELS.items()
                       for kind, snippets in kinds.items() for text in snippets)
    assert Counter((f.source.file, f.kind, contents(f.source)) for f in result.bundle.facts) == expected
    assert all(f.id == fact_id(f.ownerId, f.kind, f.source) for f in result.bundle.facts)
    validate_artifact(result.bundle, {path: (ROOT / path).read_bytes() for path in LABELS})
    Draft202012Validator(json.loads((CONTRACT_DIR / "analysis-bundle-schema.json").read_text())).validate(
        result.bundle.model_dump(mode="json"))
    assert not result.bundle.diagnostics
    assert {e.type for e in result.bundle.edges} == {"CONTAINS"}
    assert {c.status for c in result.bundle.capabilities if c.name in {"imports", "callSites"}} == {"partial"}
    assert {c.status for c in result.bundle.capabilities
            if c.name in {"callResolution", "controlFlow", "dataFlow"}} == {"unsupported"}


def test_owner_and_order_are_syntax_not_name_lookup(result):
    def owner(f):
        return result.index.get(f.ownerId)

    calls = [f for f in result.bundle.facts if f.kind == "CALL_SITE"]
    repeats = [f for f in calls if f.source.file == "worker.py" and f.attrs.callee == "run"]
    assert len({(f.id, f.source.startByte) for f in repeats}) == 2
    assert {owner(f).qualifiedName for f in repeats} == {"worker.worker"}
    assert {owner(f).type for f in calls if f.source.file == "worker.py"
            and f.attrs.callee in {"api.register", "make"}} == {"MODULE"}
    send, = (f for f in calls if f.attrs.callee == "obj.send")
    assert (send.attrs.receiver, send.attrs.member, send.attrs.arity) == ("obj", "send", None)
    assert [(a.name, contents(a.expression.source)) for a in send.attrs.arguments] == [
        (None, "task(café)"), ("key", '"private-fixture-value"'), (None, "*items"), (None, "**options")]
    assert {owner(f).attrs.signature for f in calls if f.attrs.callee == "service.run"} == {
        "send(int)", "send(String)"}
    assert {owner(f).qualifiedName for f in calls if f.attrs.callee == "render"} == {"Banner"}
    assert {(f.attrs.name, owner(f).qualifiedName) for f in result.bundle.facts if f.kind == "DECORATOR"} == {
        ("api.register", "worker.worker"), ("plugin", "Item"), ("service.tag", "Item.build")}
    parameter, = (f for f in result.bundle.facts if f.kind == "ANNOTATION" and f.attrs.name == "Input")
    assert owner(parameter).type == "PARAMETER"
    annotation, = (f for f in result.bundle.facts if f.kind == "ANNOTATION" and f.attrs.name == "meta.Label")
    assert [a.name for a in annotation.attrs.arguments] == ["value", "enabled"]
    assert annotation.attrs.arguments[1].literal.value is True


def test_import_spellings_and_syntactic_hints(result):
    imports = {f.attrs.module: f.attrs for f in result.bundle.facts if f.kind == "IMPORT_SITE"}
    assert imports[""].relativeLevel == 1 and imports[""].names == ["helpers"]
    assert imports["support"].relativeLevel == 2 and imports["support"].aliases == {"run": "work"}
    assert imports["alpha"].aliases == {"a": "alpha"} and imports["flags"].names == ["*"]
    assert imports["./api.js"].aliases == {"api": "default", "push": "send"}
    assert imports["util"].aliases == {"util": "*"}
    assert imports["./init"].names == [] and imports["./other"].syntaxKind == "reexport"
    assert imports["fs"].aliases == {"load": "read"} and imports["fs"].syntaxKind == "require"
    assert imports["./types"].extensions["typeOnly"]
    assert imports["./factory"].extensions["typeOnlyNames"] == ["Shape"]
    assert imports["a.b.Util"].extensions == {"static": True, "wildcard": True}
    assert "private-fixture-value" not in result.bundle.model_dump_json()
    assert all(f.attrs.value is None and f.attrs.redacted for f in result.bundle.facts
               if f.kind == "LITERAL" and f.attrs.literalKind == "string")


def test_public_bundle_and_relocation(tmp_path, result):
    shutil.copytree(ROOT, tmp_path / "copied")
    bundle = analyze_repository(tmp_path / "copied", AnalysisOptions(resolve_relationships=False))
    assert isinstance(bundle, AnalysisBundle) and bundle.model_dump_json() == result.bundle.model_dump_json()


def test_incomplete_extractors_keep_only_reliable_output(tmp_path, monkeypatch):
    (tmp_path / "good.js").write_text("function f() { a(); }")
    (tmp_path / "bad.py").write_text("def broken(:\n pass\n\nok()\n")
    monkeypatch.setitem(SITE_QUERIES, "javascript", QueryResource("missing.scm", ("javascript",)))
    bundle = analyze_repository(tmp_path)
    assert "QUERY_RESOURCE" in {d.code for d in bundle.diagnostics}
    assert {n.name for n in bundle.nodes if n.type == "FUNCTION"} == {"f"}
    assert not bundle.facts
    assert {c.status for c in bundle.capabilities if c.name == "callSites"} == {"unsupported"}


def test_anonymous_scopes_dynamic_calls_and_false_positives(tmp_path):
    (tmp_path / "x.js").write_text('const s = "fake()"; use(() => { function hidden() {} secret(); }); '
                                  'obj[key](); require(path);')
    (tmp_path / "W.java").write_text("class W { void run(){ new W(){ void inner(){ hidden(); } }; } }")
    bundle = analyze_repository(tmp_path)
    assert {f.attrs.callee for f in bundle.facts if f.kind == "CALL_SITE"} == {
        "use", "<expression>", "require", "W"}
    assert not [f for f in bundle.facts if f.kind == "IMPORT_SITE"]
    assert not [n for n in bundle.nodes if n.name in {"hidden", "inner"}]


def test_ts_import_equals_and_parameter_decorator(tmp_path):
    (tmp_path / "x.ts").write_text('import X = require("lib"); class C { f(@meta x: X){} }')
    r = analyze_repository_indexed(tmp_path)
    imp, dec = sorted(r.bundle.facts, key=lambda f: f.source.startByte)
    assert (imp.attrs.module, imp.attrs.syntaxKind, imp.attrs.aliases) == ("lib", "import_equals", {"X": "*"})
    assert dec.kind == "DECORATOR" and r.index.get(dec.ownerId).qualifiedName == "C.f.x"


def test_isolated_m4_reads_target_once_without_execution(tmp_path):
    root = tmp_path / "target"
    shutil.copytree(ROOT, root)
    with (root / "worker.py").open("a") as f:
        f.write('\nraise RuntimeError("must never execute target")\n')
    script = """
import os, sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from app.analysis.pipeline import analyze_repository
names = set(sys.argv[2:])
opened = Counter()
def audit(event, args):
    if event == 'open':
        path, _, flags = args
        assert not flags & (os.O_CREAT | os.O_WRONLY | os.O_RDWR | os.O_TRUNC)
        if isinstance(path, str) and Path(path).name in names:
            assert path in names
            opened[path] += 1
    if event == 'exec':
        assert args[0].co_filename not in names | {''}
    assert event not in {'os.system', 'subprocess.Popen', 'socket.connect', 'os.remove', 'os.rename'}
sys.addaudithook(audit)
bundle = analyze_repository(Path('.'))
assert {d.code for d in bundle.diagnostics} == {'RESOLUTION_INCOMPLETE'} and len(bundle.facts) > 0
assert opened == Counter(names)
"""
    subprocess.run([sys.executable, "-I", "-B", "-c", script, str(ROOT.parents[3]), *LABELS],
                   cwd=root, check=True)
