"""Independent M5 labels. Each row denotes a site (or base declaration) AND one expected target.

Match on owner, path, source text, relationship, status, target file/name and Java signature.
Same-spelling occurrences are counted separately; the test also checks original byte offsets.
"""

import json
import shutil
from collections import Counter
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from app.analysis.contracts import AnalysisBundle
from app.analysis.export_schema import CONTRACT_DIR
from app.analysis.hints import Dependency, PathMapping, PythonRoot, ResolutionHints
from app.analysis.identity import canonical_json, edge_id
from app.analysis.options import AnalysisOptions
from app.analysis.pipeline import analyze_repository_indexed
from app.analysis.validation import validate_artifact

ROOT = Path(__file__).resolve().parents[1] / "fixtures/analyzer/resolution"
HANDOFF = CONTRACT_DIR.parent / "docs/examples/m5-analysis-bundle.json"
HINTS = ResolutionHints(python_roots=tuple(PythonRoot(path=p) for p in (".", "r1", "r2")),
                        dependencies=(Dependency(language="Python", namespace="vendorlib"),),
                        path_mappings=(PathMapping(prefix="@lib", target="ui/lib"),))
OPTIONS = AnalysisOptions(resolution_hints=HINTS)

P, L = "pkg/main.py", "pkg/lib.py"
T, B, I = "ui/main.tsx", "ui/bridge.ts", "ui/lib/index.ts"
J, U, K = "java/app/Runner.java", "java/core/Tools.java", "java/core/Task.java"
W, C = "web/panel.jsx", "web/tools.cjs"


def labels():
    # Target tuples identify source declarations independently of generated IDs.
    go, worker, touch = (L, "lib.go"), (L, "lib.Worker"), (L, "lib.Worker.touch")
    tools, task = (U, "core.Tools"), (K, "core.Task")
    ctor, done, tick = [(U, f"core.Tools.{name.split('(')[0]}:{name}") for name in ("Tools(int)", "done()", "tick()")]
    emit = (I, "emit")
    out = Counter()

    def label(path, owner, text, kind, target, status="resolved", count=1):
        out[path, owner, text, kind, status, *target] += count

    def call(path, owner, text, target=None, status="resolved", count=1):
        label(path, owner, text, "CALLS", target or ("", "unknown"), status if target else "unresolved", count)

    def imported(path, owner, text, target=None):
        label(path, owner, text, "IMPORTS", target or ("", "unknown"), "resolved" if target else "unresolved")

    for target in (go, worker):
        imported(P, "main", "from .lib import go as run, Worker", target)
    imported(P, "main", "pkg.lib as tools", (L, "lib"))
    imported(P, "main", "vendorlib", ("", "knownExternal:vendorlib"))
    imported(P, "main", "nowhere")
    imported(P, "main", "from shared import twin")
    imported("pkg/api.py", "api", "from .lib import finish as exported", (L, "lib.finish"))
    imported(P, "main", "from .api import exported", (L, "lib.finish"))
    label(P, "main.Child", "Worker", "EXTENDS", worker)
    call(P, "main.start", "run()", go, count=2)
    call(P, "main.start", "tools.go()", go)
    call(P, "main.start", "Worker()", worker)
    call(P, "main.start", "Worker.ping()", (L, "lib.Worker.ping"))
    call(P, "main.start", "w.touch()", touch, "inferred")
    for text in ("w.unknown()", "twin()", "lonely()", "callbacks[0]()"):
        call(P, "main.start", text)
    for owner in ("main.start", "main.start.inner"):
        call(P, owner, "inner()", (P, "main.start.inner"))
    call(P, "main.shadow", "run()")
    call(P, "main.via_api", "exported()", (L, "lib.finish"))
    call(L, "lib.go", "finish()", (L, "lib.finish"))
    call(L, "lib.Worker.ping", "go()", go)
    call(L, "lib.Worker.use", "self.touch()", touch, "inferred")

    imported(B, B, 'export {emit as push} from "./lib";', emit)
    imported(T, T, 'import {push as send} from "./bridge";', emit)
    for name in ("boot", "Base", "Shape"):
        imported(T, T, 'import boot, {Base, type Shape} from "@lib";', (I, name))
    for kind, name in (("EXTENDS", "Base"), ("IMPLEMENTS", "Shape")):
        label(T, "Derived", name, kind, (I, name))
    call(T, "Screen", "send()", emit)
    call(T, "Screen", "boot()", (I, "boot"))
    call(T, "Screen", "new Derived()", (T, "Derived"))
    call(T, "Screen", "Shape()")
    call(I, "emit", "done()", (I, "done"))
    call(I, "boot", "emit()", emit)
    imported(W, W, 'require("./tools.cjs")', (C, "fire"))
    call(W, W, 'require("./tools.cjs")')
    call(W, "Panel", "trigger()", (C, "fire"))
    call(C, "fire", "leaf()", (C, "leaf"))

    imported(J, J, "import core.Tools;", tools)
    imported(J, J, "import core.Task;", task)
    imported(J, J, "import static core.Tools.done;", done)
    for kind, target in (("EXTENDS", tools), ("IMPLEMENTS", task)):
        label(J, "app.Runner", target[1].split(".")[-1], kind, target)
    call(J, "app.Runner.Runner", "super(1);", ctor)
    for text, signature in (("Tools.emit(1)", "emit(int)"), ('Tools.emit("fixture")', "emit(String)")):
        call(J, "app.Runner.start", text, (U, "core.Tools.emit:" + signature))
    call(J, "app.Runner.start", "Tools.choose(null)")
    call(J, "app.Runner.start", "new Tools(2)", ctor)
    call(J, "app.Runner.start", "done()", done)
    call(J, "app.Runner.start", "worker.tick()", tick, "inferred")
    call(J, "app.Runner.start", "super.tick()", tick)
    call(U, "core.Tools.emit", "done()", done)
    return out


@pytest.fixture(scope="module")
def result():
    return analyze_repository_indexed(ROOT, OPTIONS)


def observations(result):
    sites = {f.id: f for f in result.bundle.facts}
    observed = Counter()
    for edge in result.bundle.edges:
        if edge.type == "CONTAINS":
            continue
        owner, target = (result.index.get(key) for key in (edge.sourceId, edge.targetId))
        name = target.qualifiedName
        if target.language == "Java" and target.attrs.signature:
            name += ":" + target.attrs.signature
        if target.source is None:
            name = target.attrs.placeholderKind + (":" + name if target.attrs.placeholderKind == "knownExternal" else "")
        refs = [sites[key].source for key in edge.attrs.siteIds] or edge.evidence
        for ref in refs:
            text = (ROOT / ref.file).read_bytes()[ref.startByte:ref.endByte].decode()
            observed[ref.file, owner.qualifiedName, text.splitlines()[0], edge.type, edge.status,
                     target.source.file if target.source else "", name] += 1
    return observed


def test_multifile_labels(result):
    expected, actual = labels(), observations(result)
    # Both sites have a true target. Count these misses against recall while
    # permitting a future resolver to establish either one with source evidence.
    missed = expected - actual
    assert all(path == P and text in {"from .api import exported", "exported()"} and status == "resolved"
               for path, _, text, _, status, _, _ in missed)
    abstentions = Counter({(*key[:4], "unresolved", "", "unknown"): count for key, count in missed.items()})
    assert actual - expected == abstentions
    sites = {s.id for s in result.bundle.facts if s.kind in {"IMPORT_SITE", "CALL_SITE"}}
    assert sites == {key for e in result.bundle.edges for key in e.attrs.siteIds}
    assert all(e.id == edge_id(e.sourceId, e.targetId, e.type, e.status) for e in result.bundle.edges)
    assert {c.status for c in result.bundle.capabilities if c.name == "callResolution"} == {"partial"}
    assert {c.status for c in result.bundle.capabilities if c.name in {"dataFlow", "controlFlow"}} == {"unsupported"}


def test_candidates_and_aggregation(result):
    edges, index = result.bundle.edges, result.index
    py = next(e for e in edges if e.type == "CALLS" and index.get(e.targetId).name == "twin")
    assert {index.get(i).source.file for i in py.attrs.candidateIds} == {"r1/shared.py", "r2/shared.py"}
    java = next(e for e in edges if index.get(e.targetId).name == "Tools.choose")
    assert {index.get(i).attrs.signature for i in java.attrs.candidateIds} == {"choose(Integer)", "choose(String)"}
    repeated = next(e for e in edges if len(e.attrs.siteIds) == 3)
    assert len({ref.startByte for ref in repeated.evidence}) == 3
    ticks = [e for e in edges if e.type == "CALLS" and index.get(e.targetId).name == "tick"]
    assert len({(e.sourceId, e.targetId) for e in ticks}) == 1
    assert {e.status for e in ticks} == {"resolved", "inferred"}
    assert any(e.type == "CALLS" and e.sourceId == e.targetId for e in edges)


def test_cross_file_evidence(result):
    b = result.bundle.model_copy(deep=True)
    edge = next(e for e in b.edges if e.type == "CALLS" and e.status == "resolved"
                and e.evidence[0].file != result.index.get(e.targetId).source.file)
    edge.evidence.append(result.index.get(edge.targetId).source)
    validate_artifact(b)
    edge.evidence.append(result.index.by_file("r2/shared.py")[0].source)
    with pytest.raises(ValueError, match="unrelated"):
        validate_artifact(b)


def original_sources():
    return {path.relative_to(ROOT).as_posix(): path.read_bytes()
            for path in ROOT.rglob("*") if path.is_file()}


@pytest.mark.parametrize("edge_type,source_name,target_name", [
    ("CALLS", "boot", "Screen"),
    ("EXTENDS", "Derived", "Shape"),
])
def test_redirected_relationship_requires_producer_context(result, edge_type, source_name, target_name):
    bundle = result.bundle.model_copy(deep=True)
    nodes = {node.id: node for node in bundle.nodes}
    edge = next(item for item in bundle.edges if item.type == edge_type
                and nodes[item.sourceId].name == source_name)
    target = next(node for node in bundle.nodes if node.name == target_name)
    assert target.id != edge.targetId
    edge.targetId = target.id
    edge.id = edge_id(edge.sourceId, edge.targetId, edge.type, edge.status)
    sources = original_sources()

    # Structural and original-byte validation cannot replay binding intent.
    validate_artifact(bundle, sources)
    with pytest.raises(ValueError, match="producer decision"):
        validate_artifact(bundle, sources, decisions=result.decisions)


def test_unrelated_supporting_site_is_rejected(result):
    bundle = result.bundle.model_copy(deep=True)
    nodes = {node.id: node for node in bundle.nodes}
    edge = next(item for item in bundle.edges if item.type == "CALLS"
                and nodes[item.targetId].name == "finish"
                and item.attrs.extensions.get("supportingSiteIds"))
    unrelated = next(fact for fact in bundle.facts if fact.kind == "IMPORT_SITE"
                     and fact.source.file == "pkg/main.py" and fact.attrs.module == "lib")
    edge.attrs.extensions["supportingSiteIds"] = sorted(
        [*edge.attrs.extensions["supportingSiteIds"], unrelated.id])
    edge.evidence.append(unrelated.source)

    with pytest.raises(ValueError, match="supporting site does not bind"):
        validate_artifact(bundle, original_sources())
    with pytest.raises(ValueError, match="supporting site does not bind"):
        validate_artifact(bundle, original_sources(), decisions=result.decisions)


def test_site_attribute_tamper_requires_producer_context(result):
    bundle = result.bundle.model_copy(deep=True)
    site = next(fact for fact in bundle.facts if fact.kind == "CALL_SITE"
                and fact.attrs.callee == "exported")
    site.attrs.callee = "other"
    sources = original_sources()

    validate_artifact(bundle, sources)
    with pytest.raises(ValueError, match="site fact differs"):
        validate_artifact(bundle, sources, decisions=result.decisions)


def test_legitimate_aliases_and_reexports_pass_producer_context(result):
    validate_artifact(result.bundle, original_sources(), decisions=result.decisions)


def test_hints_are_optional_and_canonical(result):
    assert ResolutionHints(python_roots=tuple(reversed(HINTS.python_roots))) == ResolutionHints(python_roots=HINTS.python_roots)
    plain = analyze_repository_indexed(ROOT)
    assert plain.bundle.snapshotId != result.bundle.snapshotId
    assert not any(n.attrs.placeholderKind == "knownExternal" for n in plain.bundle.nodes)
    assert not any(e.type == "IMPLEMENTS" and e.status == "resolved" and e.evidence[0].file == T for e in plain.bundle.edges)


def scenario(root, files, options=AnalysisOptions()):
    for path, content in files.items():
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content)
    return analyze_repository_indexed(root, options)


def decisions(result, filename):
    sites = {f.id: f for f in result.bundle.facts if f.kind == "CALL_SITE" and f.source.file == filename}
    return {(sites[key].attrs.callee, sites[key].source.startLine):
            (edge.status, result.index.get(edge.targetId).qualifiedName)
            for edge in result.bundle.edges if edge.type == "CALLS" for key in edge.attrs.siteIds if key in sites}


def python_calls(result):
    sites = {f.id: f for f in result.bundle.facts if f.kind == "CALL_SITE"}
    return {(sites[key].attrs.callee, sites[key].source.startLine): edge
            for edge in result.bundle.edges if edge.type == "CALLS"
            for key in edge.attrs.siteIds if key in sites}


@pytest.mark.parametrize("source,status,reason", [
    ("def chosen(): pass\nchosen()\n", "resolved", None),
    ("if flag:\n    def chosen(): pass\nchosen()\n", "inferred", "conditionally established"),
    ("for _ in items:\n    def chosen(): pass\nchosen()\n", "inferred", "conditionally established"),
    ("while flag:\n    def chosen(): pass\nchosen()\n", "inferred", "conditionally established"),
    ("try:\n    def chosen(): pass\nexcept Exception:\n    chosen = None\nchosen()\n",
     "unresolved", "not unique"),
    ("def chosen(): pass\ndef chosen(): pass\nchosen()\n", "unresolved", "Ambiguous"),
    ("def chosen(): pass\nchosen = 1\nchosen()\n", "unresolved", "not a unique callable"),
])
def test_python_conditional_and_competing_definitions(tmp_path, source, status, reason):
    result = scenario(tmp_path, {"m.py": source})
    edge, = python_calls(result).values()
    assert edge.status == status
    if reason is not None:
        assert reason in edge.attrs.resolutionReason
    target = result.index.get(edge.targetId)
    if status == "resolved":
        assert target.qualifiedName == "m.chosen"
    elif status == "inferred":
        assert target.qualifiedName == "m.chosen"
    else:
        assert target.attrs.placeholderKind == "unknown"


def test_python_conditional_class_declaration_is_inferred(tmp_path):
    result = scenario(tmp_path, {
        "m.py": "if flag:\n    class Chosen:\n        pass\nChosen()\n",
    })
    edge, = python_calls(result).values()
    assert edge.status == "inferred"
    assert "conditionally established" in edge.attrs.resolutionReason
    assert result.index.get(edge.targetId).qualifiedName == "m.Chosen"


def test_python_reexport_chain_is_source_backed(tmp_path):
    result = scenario(tmp_path, {
        "main.py": "from pkg import func\nfunc()\n",
        "pkg/__init__.py": "from .api import func\n",
        "pkg/api.py": "from .lib import func\n",
        "pkg/lib.py": "def func():\n    pass\n",
    })
    edge, = (e for e in python_calls(result).values() if e.status == "resolved")
    assert result.index.get(edge.targetId).source.file == "pkg/lib.py"
    support = edge.attrs.extensions["supportingSiteIds"]
    assert len(support) == 2
    facts = {f.id: f for f in result.bundle.facts}
    evidence = {ref.model_dump_json() for ref in edge.evidence}
    assert {facts[key].source.model_dump_json() for key in support} <= evidence


def test_python_reexport_alias_is_source_backed(tmp_path):
    result = scenario(tmp_path, {
        "main.py": "from pkg import alias\nalias()\n",
        "pkg/__init__.py": "from .lib import func as alias\n",
        "pkg/lib.py": "def func():\n    pass\n",
    })
    edge, = (e for e in python_calls(result).values() if e.status == "resolved")
    assert edge.attrs.extensions["supportingSiteIds"]
    assert result.index.get(edge.targetId).source.file == "pkg/lib.py"


@pytest.mark.parametrize("files", [
    {"pkg/__init__.py": "if flag:\n    from .lib import func\n", "pkg/lib.py": "def func():\n    pass\n"},
    {"pkg/__init__.py": "from .lib import *\n", "pkg/lib.py": "def func():\n    pass\n"},
    {"pkg/__init__.py": "from .api import func\n", "pkg/api.py": "from . import func\n"},
])
def test_python_reexports_preserve_conditional_wildcard_and_cycle_uncertainty(tmp_path, files):
    result = scenario(tmp_path, {"main.py": "from pkg import func\nfunc()\n", **files})
    call, = python_calls(result).values()
    assert call.status == "unresolved"
    assert result.index.get(call.targetId).attrs.placeholderKind == "unknown"
    assert not any(e.type == "CALLS" and e.status == "resolved" and
                   result.index.get(e.targetId).source
                   and result.index.get(e.targetId).source.file == "pkg/lib.py"
                   for e in result.bundle.edges)


def test_java_package_wildcard_and_visibility(tmp_path):
    files = {"p/A.java": """package p; public class A {
 public static void yes() {} private static void secret() {} static void internal() {}
}""", "q/A.java": "package q; public class A { public static void yes() {} }",
             "p/Same.java": "package p; class Same { void f() { A.internal(); } }",
             "r/Only.java": "package r; import p.*; class Only { void f() { A.yes(); A.secret(); A.internal(); } }",
             "r/Both.java": "package r; import p.*; import q.*; class Both { void f() { A.yes(); } }",
             "r/Static.java": "package r; import static p.A.*; class Static { void f() { yes(); secret(); } }"}
    r = scenario(tmp_path, files)
    assert decisions(r, "p/Same.java")["A.internal", 1] == ("resolved", "p.A.internal")
    assert decisions(r, "r/Only.java") == {("A.yes", 1): ("resolved", "p.A.yes"),
                                           ("A.secret", 1): ("unresolved", "A.secret"),
                                           ("A.internal", 1): ("unresolved", "A.internal")}
    assert decisions(r, "r/Both.java")["A.yes", 1][0] == "unresolved"
    assert decisions(r, "r/Static.java") == {("yes", 1): ("resolved", "p.A.yes"), ("secret", 1): ("unresolved", "secret")}


def test_imported_namespaces_and_temporal_shadowing(tmp_path):
    r = scenario(tmp_path, {
        "lib.js": "export function run() {}",
        "main.js": """import * as ns from './lib.js';
ns.run(); ns();
before(); function before() {}
{ before(); const before = unused; }
before();
""", "job.cjs": "function job() {} module.exports = job;",
        "use.cjs": "const f = require('./job.cjs'); f();",
        "pkg/entry.py": """from . import sub
sub.work()
def start():
    run()
    from .sub import work as run
    run()
if condition:
    from .sub import work as maybe
maybe()
""", "pkg/sub.py": "def work(): pass",
        "pkg/__init__.py": "", "root.py": "from .pkg.sub import work\nwork()\n"})
    assert decisions(r, "main.js") == {("ns.run", 2): ("resolved", "run"), ("ns", 2): ("unresolved", "ns"),
                                       ("before", 3): ("resolved", "before"), ("before", 4): ("unresolved", "before"),
                                       ("before", 5): ("resolved", "before")}
    assert decisions(r, "use.cjs")["f", 1] == ("resolved", "job")
    assert decisions(r, "pkg/entry.py") == {("sub.work", 2): ("resolved", "sub.work"),
                                            ("run", 4): ("unresolved", "run"), ("run", 6): ("resolved", "sub.work"),
                                            ("maybe", 9): ("unresolved", "maybe")}
    assert decisions(r, "root.py")["work", 2][0] == "unresolved"


def test_namespace_root_and_extension_ambiguity(tmp_path):
    opts = AnalysisOptions(resolution_hints=ResolutionHints(python_roots=(PythonRoot(path="src", namespace="vendor"),)))
    r = scenario(tmp_path, {"src/mod.py": "def work(): pass", "use.py": "import vendor.mod\nvendor.mod.work()",
                            "x.ts": "export function run() {}", "x.js": "export function run() {}",
                            "main.ts": "import {run} from './x'; run();"}, opts)
    assert decisions(r, "use.py")["vendor.mod.work", 2] == ("resolved", "mod.work")
    assert decisions(r, "main.ts")["run", 1][0] == "unresolved"


def test_framework_arguments_recoverable_only_by_source_reference(tmp_path):
    r = scenario(tmp_path, {"route.py": '@api.get("/fake/:id")\ndef get(): pass\n',
                            "Web.java": '@Path("/fake/:id") class Web {}'})
    annotations = [f for f in r.bundle.facts if f.kind in {"DECORATOR", "ANNOTATION"}]
    assert len(annotations) == 2
    for f in annotations:
        arg, = f.attrs.arguments
        ref = arg.expression.source
        assert arg.literal.redacted and arg.literal.value is None and arg.expression.text is None
        assert (tmp_path / ref.file).read_bytes()[ref.startByte:ref.endByte] == b'"/fake/:id"'
    assert "/fake/:id" not in canonical_json(r.bundle)


@pytest.mark.parametrize("model,kwargs", [
    (PathMapping, {"prefix": "@src", "target": "../escape"}),
    (PathMapping, {"prefix": "x//y", "target": "src"}),
    (PythonRoot, {"path": "/private", "namespace": "pkg"}),
    (PythonRoot, {"namespace": "bad/name"}),
    (Dependency, {"language": "Java", "namespace": "bad..namespace"}),
])
def test_invalid_hints(model, kwargs):
    with pytest.raises(ValidationError):
        model(**kwargs)


def test_handoff_is_live_and_relocatable(result, tmp_path):
    root = tmp_path / "checkout"
    shutil.copytree(ROOT, root)
    before = {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    again = analyze_repository_indexed(root, OPTIONS).bundle
    assert before == {p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    assert canonical_json(again) == canonical_json(result.bundle)
    raw = HANDOFF.read_text()
    artifact = AnalysisBundle.model_validate_json(raw)
    validate_artifact(artifact, {key.as_posix(): data for key, data in before.items()})
    Draft202012Validator(json.loads((CONTRACT_DIR / "analysis-bundle-schema.json").read_bytes())).validate(json.loads(raw))
    # Parser versions are part of snapshotId; clean deployments need the tested pins.
    assert canonical_json(artifact) == canonical_json(again)
    assert str(ROOT) not in raw and '\\"fixture\\"' not in raw


if __name__ == "__main__":
    import sys

    run = analyze_repository_indexed(ROOT, OPTIONS)
    if sys.argv[1:] == ["--write-handoff"]:
        HANDOFF.parent.mkdir(parents=True, exist_ok=True)
        HANDOFF.write_text(canonical_json(run.bundle) + "\n")
    expected, observed = labels(), observations(run)
    for kind in ("IMPORTS", "CALLS", "EXTENDS", "IMPLEMENTS"):
        gold = Counter({row: n for row, n in expected.items() if row[3] == kind})
        pred = Counter({row: n for row, n in observed.items() if row[3] == kind})
        totals = Counter()
        for row, n in pred.items():
            totals[row[4]] += n
        resolved = Counter({row: n for row, n in pred.items() if row[4] == "resolved"})
        print(kind, dict(totals), "correct resolved", (resolved & gold).total(), "resolvable",
              sum(n for row, n in gold.items() if row[4] == "resolved"), "all", gold.total(),
              "false positives", (resolved - gold).total())
