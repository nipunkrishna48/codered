"""Hand labels, not an extractor. See contracts/README.md for sample regeneration."""

import json
import sys
from pathlib import Path
from typing import get_args

import pytest
from jsonschema import Draft202012Validator, ValidationError

from app.analysis.contracts import AnalysisBundle, Artifact, CapabilityName, GraphSnapshot
from app.analysis.export_schema import CONTRACT_DIR
from app.analysis.identity import (
    canonical_data, edge_id, entity_id, fact_id, file_id, graph_snapshot_id, source_snapshot_id,
)
from app.analysis.source import SourceBytes
from app.analysis.validation import validate_artifact

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/analyzer/contract"
LANG = {"main.py": "Python", "client.js": "JavaScript", "Worker.java": "Java"}


def originals():
    return {path: (FIXTURES / path).read_bytes() for path in LANG}


def samples():
    views = {p: SourceBytes(p, data) for p, data in originals().items()}
    files = [view.record(LANG[p], "parsed") for p, view in views.items()]
    nodes, edges, facts = [], [], []
    py = "main.py"

    def region(path, first, last):
        view = views[path]
        stop = view.line_starts[last] if last < len(view.line_starts) else len(view.data)
        return view.span(view.line_starts[first - 1], stop)

    def token(line, text, *, last=False):
        view = views[py]
        start = view.line_starts[line - 1]
        stop = view.line_starts[line]
        find = view.data.rindex if last else view.data.index
        offset = find(text.encode(), start, stop)
        return view.span(offset, offset + len(text.encode()))

    def edge(owner, target, kind, evidence, status="resolved", **attrs):
        edges.append(dict(id=edge_id(owner, target, kind, status), sourceId=owner, targetId=target,
                          type=kind, status=status, evidence=evidence, attrs=attrs))

    def declaration(path, kind, scope, signature, first, last, parent):
        namespace = [Path(path).stem]
        ident = entity_id(LANG[path], path, namespace, kind, scope, signature)
        ref = region(path, first, last)
        nodes.append(dict(id=ident, type=kind, name=scope[-1], qualifiedName=".".join(namespace + scope),
                          language=LANG[path], source=ref, attrs={"signature": " ".join(signature)}))
        edge(parent, ident, "CONTAINS", [ref])
        return ident

    for f in files:
        nodes.append(dict(id=file_id(f.path), type="FILE", name=f.path, qualifiedName=f.path,
                          language=f.language, source=views[f.path].span(0, f.sizeBytes), attrs={}))
    twice = declaration(py, "FUNCTION", ["double"], ["value"], 3, 4, file_id(py))
    choose = declaration(py, "FUNCTION", ["choose"], ["value"], 6, 10, file_id(py))
    declaration("client.js", "FUNCTION", ["combine"], ["left", "right"], 1, 3, file_id("client.js"))
    java = "Worker.java"
    worker = declaration(java, "CLASS", ["Worker"], [], 1, 4, file_id(java))
    for line, parameter in [(2, "int"), (3, "String")]:
        declaration(java, "METHOD", ["Worker", "count"], [parameter], line, line, worker)

    def fact(owner, kind, ref, **attrs):
        ident = fact_id(owner, kind, ref)
        facts.append(dict(id=ident, ownerId=owner, kind=kind, language="Python", source=ref, attrs=attrs))
        return ident

    imported = token(1, "from helpers import notify")
    site = fact(file_id(py), "IMPORT_SITE", imported, module="helpers", syntaxKind="from",
                names=["notify"], aliases={}, relativeLevel=0)
    unknown = entity_id("Python", py, ["main"], "EXTERNAL_SYMBOL", ["helpers"], [])
    nodes.append(dict(id=unknown, type="EXTERNAL_SYMBOL", name="helpers", qualifiedName="helpers",
                      source=None, language="Python", attrs={"placeholderKind": "unknown"}))
    edge(file_id(py), unknown, "IMPORTS", [imported], "unresolved", siteIds=[site],
         resolutionReason="No approved module binding in this fixture.", dependencyKind="unknown")

    calls, sites = [], []
    for line, arg in [(7, "value"), (9, "result")]:
        ref = token(line, f"double({arg})")
        expr = dict(source=token(line, arg, last=True), text=arg)
        site = fact(choose, "CALL_SITE", ref, callee="double", syntaxKind="direct",
                    scope=["choose"], arguments=[{"expression": expr}], arity=1)
        fact(choose, "DATA_ARGUMENT", expr["source"], callSiteId=site, index=0, expression=expr)
        calls.append(ref)
        sites.append(site)
    edge(choose, twice, "CALLS", calls, siteIds=sites, dependencyKind="internal")

    assignment = token(7, "result = double(value)")
    fact(choose, "DATA_ASSIGNMENT", assignment, target=dict(text="result", source=token(7, "result")),
         value=dict(text="double(value)", source=calls[0]))
    final_return = token(10, "return result")
    fact(choose, "DATA_RETURN", final_return, expression=dict(text="result", source=token(10, "result")))

    def instruction(kind, ref, **fields):
        return dict(id=fact_id(choose, f"instruction:{kind}", ref), kind=kind, ownerId=choose,
                    source=ref, supportStatus="supported", **fields)

    decision = instruction("IF", region(py, 8, 9), condition=dict(source=token(8, "result")),
                           groups=[dict(name="then", instructions=[
                               instruction("RETURN", token(9, "return double(result)"), callSiteIds=[sites[1]])
                           ])])
    body = region(py, 7, 10)
    root = instruction("SEQUENCE", body, groups=[dict(name="body", instructions=[
        instruction("ASSIGN", assignment, callSiteIds=[sites[0]]), decision, instruction("RETURN", final_return)
    ])])
    fact(choose, "CONTROL_IR", body, root=root)

    version = "mock-m0"
    snapshot = source_snapshot_id(files, version, versions={"labels": "1"}, options={})
    caps = [dict(language=lang, name=name, status="unsupported",
                 reason="Hand-labeled example; no adapter measured.")
            for lang in LANG.values() for name in get_args(CapabilityName)]
    bundle = AnalysisBundle(schemaVersion="2.0", analyzerVersion=version, snapshotId=snapshot,
                            languages=list(LANG.values()), files=files, nodes=nodes, edges=edges,
                            facts=facts, capabilities=caps, diagnostics=[dict(code="MOCK_FIXTURE", severity="info",
                            message="Hand-labeled contract example, not analyzer output.")])

    # Only the graph example includes blocks. These two blocks are illustrative, not a full CFG.
    blocks = []
    for role, ref in [("branch", token(8, "if result:")), ("then", token(9, "return double(result)"))]:
        ident = entity_id("Python", py, ["main"], "BASIC_BLOCK", ["choose", role], [])
        nodes.append(dict(id=ident, type="BASIC_BLOCK", name=role, qualifiedName=f"main.choose.{role}",
                          language="Python", source=ref, attrs={}))
        edge(choose, ident, "CONTAINS", [ref])
        blocks.append(ident)
    edge(blocks[0], blocks[1], "FLOWS_TO", [token(8, "if result:")])
    graph_data = bundle.model_dump(exclude={"snapshotId"})
    graph_data.update(nodes=nodes, edges=edges)
    enriched = Artifact.model_validate(graph_data)
    graph = GraphSnapshot(**graph_data, sourceSnapshotId=snapshot, enrichmentVersion="mock-1",
                          snapshotId=graph_snapshot_id(enriched, snapshot, "mock-1"))
    return bundle, graph


def sample_bytes(model):
    return (json.dumps(canonical_data(model), indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


@pytest.mark.parametrize("index,filename,schema,model", [
    (0, "sample-bundle.json", "analysis-bundle-schema.json", AnalysisBundle),
    (1, "sample-graph.json", "graph-schema.json", GraphSnapshot),
])
def test_published_sample(index, filename, schema, model):
    raw = (CONTRACT_DIR / filename).read_bytes()
    definition = json.loads((CONTRACT_DIR / schema).read_bytes())
    Draft202012Validator.check_schema(definition)
    Draft202012Validator(definition).validate(json.loads(raw))
    artifact = model.model_validate_json(raw)
    validate_artifact(artifact, originals())
    assert raw == sample_bytes(samples()[index])
    assert len({n.id for n in artifact.nodes if n.name == "count" and n.type == "METHOD"}) == 2
    calls = next(e for e in artifact.edges if e.type == "CALLS")
    assert len(set(calls.attrs.siteIds)) == 2
    assert {r.startLine for r in calls.evidence} == {7, 9}
    source = originals()["main.py"]
    assert {source[r.startByte:r.endByte] for r in calls.evidence} == {b"double(value)", b"double(result)"}
    control = next(f for f in artifact.facts if f.kind == "CONTROL_IR")
    body = control.attrs.root.groups[0].instructions
    assert [i.kind for i in body] == ["ASSIGN", "IF", "RETURN"]
    assert body[1].groups[0].instructions[0].kind == "RETURN"
    assert any(e.type == "FLOWS_TO" for e in artifact.edges) == (model is GraphSnapshot)
    assert {c.status for c in artifact.capabilities} == {"unsupported"}


def test_independent_schema_rejects_mismatched_fact_payload():
    data = json.loads((CONTRACT_DIR / "sample-bundle.json").read_bytes())
    site = next(f for f in data["facts"] if f["kind"] == "CALL_SITE")
    site["kind"] = "DATA_ARGUMENT"  # Keep CALL_SITE attrs; discriminator now disagrees.
    schema = json.loads((CONTRACT_DIR / "analysis-bundle-schema.json").read_bytes())
    with pytest.raises(ValidationError):
        Draft202012Validator(schema).validate(data)


if __name__ == "__main__" and sys.argv[1:] == ["--write-samples"]:
    for filename, example in zip(("sample-bundle.json", "sample-graph.json"), samples(), strict=True):
        validate_artifact(example, originals())
        (CONTRACT_DIR / filename).write_bytes(sample_bytes(example))
