import json
from copy import deepcopy

import pytest

from app.analysis.contracts import AnalysisBundle, GraphSnapshot
from app.analysis.export_schema import CONTRACT_DIR
from app.analysis.identity import (
    canonical_json, edge_id, entity_id, fact_id, file_id, graph_snapshot_id, source_snapshot_id,
)
from app.analysis.source import SourceBytes


@pytest.mark.parametrize("change", [
    {"language": "Kotlin"}, {"path": "src/Worker.java"}, {"namespace": ["other"]}, {"kind": "FUNCTION"},
    {"lexical_path": ["Other", "run"]}, {"signature": ["String"]}, {"occurrence": 1},
])
def test_semantic_dimensions(change):
    args = dict(language="Java", path="Worker.java", namespace=["demo"], kind="METHOD",
                lexical_path=["Worker", "run"], signature=["int"], occurrence=0)
    assert entity_id(**args) != entity_id(**(args | change))


def test_snapshot_changes_while_symbol_identity_survives_whitespace():
    def keys(source):
        file = SourceBytes("x.py", source).record("Python", "parsed")
        return (entity_id("Python", file.path, ["x"], "FUNCTION", ["f"], ["a"]),
                source_snapshot_id([file], "v", versions={"python": "1"}, options={}))
    before = keys(b"def f(a): pass")
    after = keys(b"\n\ndef f( a ):\n    pass\n")
    assert before[0] == after[0] and before[1] != after[1]


def test_snapshot_fingerprints_all_input_dimensions():
    files = [SourceBytes(name, b"x").record("Python", "parsed") for name in ["b.py", "a.py"]]
    def key(files, version="1", grammar="2", options=None):
        return source_snapshot_id(files, version, versions={"grammar": grammar}, options=options or {})
    assert key(files) == key(files[::-1])
    assert len({key(files), key(files[:1]), key(files, version="2"), key(files, grammar="3"),
                key(files, options={"roots": ["src"]})}) == 5
    assert file_id("b.py") != file_id("a.py")


def test_sites_and_relationship_identity():
    source = SourceBytes("a.js", b"f(); f();")
    one, two = source.span(0, 3), source.span(5, 8)
    assert len({fact_id("caller", "CALL_SITE", one), fact_id("caller", "CALL_SITE", two),
                fact_id("caller", "CALL_SITE", one, 1), fact_id("caller", "DATA_RETURN", one)}) == 4
    assert edge_id("a", "b", "CALLS", "resolved") != edge_id("b", "a", "CALLS", "resolved")
    assert edge_id("a", "b", "CALLS", "resolved") != edge_id("a", "b", "CALLS", "inferred")


def test_canonical_permutations_but_not_instruction_or_argument_order():
    data = json.loads((CONTRACT_DIR / "sample-bundle.json").read_bytes())
    site = next(f for f in data["facts"] if f["kind"] == "CALL_SITE")
    args = site["attrs"]["arguments"]
    other = deepcopy(args[0])
    other["expression"]["text"] = "second"
    args.append(other)
    site["attrs"]["arity"] = 2
    def encode():
        return canonical_json(AnalysisBundle.model_validate(data))
    initial = encode()
    for name in ["languages", "files", "nodes", "edges", "facts", "capabilities", "diagnostics"]:
        data[name].reverse()
    for edge in data["edges"]:
        edge["evidence"].reverse()
        edge["attrs"]["siteIds"].reverse()
    assert initial == encode()
    args.reverse()
    assert initial != encode()
    args.reverse()
    root = next(f["attrs"]["root"] for f in data["facts"] if f["kind"] == "CONTROL_IR")
    root["groups"][0]["instructions"].reverse()
    assert initial != encode()


def test_graph_provenance():
    graph = GraphSnapshot.model_validate_json((CONTRACT_DIR / "sample-graph.json").read_bytes())
    source = AnalysisBundle.model_validate_json((CONTRACT_DIR / "sample-bundle.json").read_bytes())
    assert graph.sourceSnapshotId == source.snapshotId != graph.snapshotId
    assert graph_snapshot_id(graph, source.snapshotId, graph.enrichmentVersion) == graph.snapshotId
    assert graph_snapshot_id(graph, source.snapshotId, "other") != graph.snapshotId
    assert graph_snapshot_id(source, source.snapshotId, graph.enrichmentVersion) != graph.snapshotId
