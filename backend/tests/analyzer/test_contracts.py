import json
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from app.analysis.contracts import AnalysisBundle, Diagnostic, Fact, GraphSnapshot, LiteralAttrs, NodeAttrs
from app.analysis.export_schema import CONTRACT_DIR
from app.analysis.validation import validate_artifact


@pytest.fixture
def data():
    return json.loads((CONTRACT_DIR / "sample-bundle.json").read_bytes())


def check(data):
    validate_artifact(AnalysisBundle.model_validate(data))


def edge(data, kind):
    return next(e for e in data["edges"] if e["type"] == kind)


def fact(data, kind):
    return next(f for f in data["facts"] if f["kind"] == kind)


@pytest.mark.parametrize("collection", ["nodes", "edges", "facts", "files", "capabilities", "languages"])
def test_duplicate_identity(data, collection):
    data[collection].append(data[collection][0])
    with pytest.raises(ValueError, match="duplicate"):
        check(data)


@pytest.mark.parametrize("field", ["sourceId", "targetId"])
def test_dangling_endpoint(data, field):
    edge(data, "CALLS")[field] = "absent"
    with pytest.raises(ValueError, match="endpoint"):
        check(data)


def test_duplicate_identity_across_kinds(data):
    data["edges"][0]["id"] = data["nodes"][0]["id"]
    with pytest.raises(ValueError, match="duplicate record ID"):
        check(data)


def test_duplicate_semantic_relationship(data):
    duplicate = deepcopy(edge(data, "CALLS"))
    duplicate["id"] = "different-id"
    data["edges"].append(duplicate)
    with pytest.raises(ValueError, match="duplicate relationship"):
        check(data)


@pytest.mark.parametrize("field,value", [("status", "confirmed"), ("type", "INHERITS")])
def test_legacy_edge_enums_are_not_v2(data, field, value):
    edge(data, "CALLS")[field] = value
    with pytest.raises(ValidationError):
        AnalysisBundle.model_validate(data)


def test_placeholder_semantics(data):
    imported = edge(data, "IMPORTS")
    imported["attrs"]["dependencyKind"] = "external"
    with pytest.raises(ValueError, match="unknown placeholder"):
        check(data)
    imported["attrs"]["dependencyKind"] = "unknown"
    imported["status"] = "resolved"
    with pytest.raises(ValueError, match="unknown placeholder"):
        check(data)
    imported["status"] = "unresolved"
    imported["targetId"] = imported["sourceId"]
    with pytest.raises(ValueError, match="unknown placeholder"):
        check(data)


def test_candidate_and_inference_reason(data):
    call = edge(data, "CALLS")
    call["status"] = "inferred"
    with pytest.raises(ValueError, match="reason"):
        check(data)
    call["attrs"]["resolutionReason"] = "Candidate visible in lexical scope"
    call["attrs"]["candidateIds"] = ["missing"]
    with pytest.raises(ValueError, match="unknown candidate"):
        check(data)
    call["attrs"]["candidateIds"] = [call["targetId"]]
    check(data)


def test_recursive_calls_are_legal(data):
    call = edge(data, "CALLS")
    call["targetId"] = call["sourceId"]
    check(data)
    contains = edge(data, "CONTAINS")
    contains["targetId"] = contains["sourceId"]
    with pytest.raises(ValueError, match="self-containment"):
        check(data)


@pytest.mark.parametrize("issue", ["absent", "wrong_kind", "owner", "lost_evidence", "no_sites"])
def test_call_sites_require_consistent_evidence(data, issue):
    call = edge(data, "CALLS")
    if issue == "absent":
        call["attrs"]["siteIds"] = ["missing"]
    elif issue == "wrong_kind":
        call["attrs"]["siteIds"] = [fact(data, "IMPORT_SITE")["id"]]
    elif issue == "owner":
        call["sourceId"] = call["targetId"]
    elif issue == "lost_evidence":
        call["evidence"].pop()
    else:
        call["attrs"]["siteIds"] = []
    with pytest.raises(ValueError, match="site|evidence"):
        check(data)


@pytest.mark.parametrize("issue", ["owner", "argument_site", "argument_index", "expression", "instruction",
                                  "variable", "instruction_site", "duplicate_instruction"])
def test_nested_integrity(data, issue):
    arg = fact(data, "DATA_ARGUMENT")
    root = fact(data, "CONTROL_IR")["attrs"]["root"]
    if issue == "owner":
        arg["ownerId"] = "missing"
    elif issue == "argument_site":
        arg["attrs"]["callSiteId"] = fact(data, "IMPORT_SITE")["id"]
    elif issue == "argument_index":
        arg["attrs"]["index"] = 99
    elif issue == "expression":
        arg["attrs"]["expression"]["symbolIds"] = ["missing"]
    elif issue == "instruction":
        root["ownerId"] = "missing"
    elif issue == "variable":
        root["variableIds"] = [arg["ownerId"]]
    elif issue == "instruction_site":
        root["callSiteIds"] = [arg["id"]]
    else:
        root["id"] = root["groups"][0]["instructions"][0]["id"]
    with pytest.raises(ValueError):
        check(data)


def test_capability_overrides_and_missing_entries(data):
    cap = deepcopy(data["capabilities"][0])
    cap["file"] = "unknown.file"
    data["capabilities"].append(cap)
    with pytest.raises(ValueError, match="capability scope"):
        check(data)
    del data["capabilities"][-2:]
    with pytest.raises(ValueError, match="incomplete"):
        check(data)


@pytest.mark.parametrize("field,value", [("schemaVersion", 2), ("unexpected", {}),
                                        ("snapshotId", "abc"), ("analyzerVersion", None)])
def test_contract_rejects_incompatible_fields(data, field, value):
    data[field] = value
    with pytest.raises(ValidationError):
        AnalysisBundle.model_validate(data)


@pytest.mark.parametrize("value", [{"v": object()}, {"v": b"text"}, {"v": float("inf")},
                                   {"v": "x" * 8193}, {1: "bad key"}])
def test_extension_metadata_is_bounded_json(value):
    with pytest.raises(ValidationError):
        NodeAttrs(extensions=value)


def test_typed_fact_payloads_and_annotation_literals(data):
    args = fact(data, "CALL_SITE")
    args["attrs"]["arguments"] = "x,y"
    with pytest.raises(ValidationError):
        AnalysisBundle.model_validate(data)
    annotation = {**args, "kind": "DECORATOR", "attrs": {
        "receiver": "app", "name": "get", "arguments": [{
            "expression": {"source": args["source"]},
            "literal": {"literalKind": "string", "redacted": True, "value": None},
        }], "extensions": {"dialect": "example"},
    }}
    model = TypeAdapter(Fact)
    assert model.validate_python(annotation).attrs.receiver == "app"
    annotation["attrs"]["arguments"][0]["literal"]["value"] = "not-redacted"
    with pytest.raises(ValidationError):
        model.validate_python(annotation)


def test_wrong_originals_and_nested_offsets(data):
    fixture_dir = Path(__file__).resolve().parents[1] / "fixtures/analyzer/contract"
    originals = {f["path"]: (fixture_dir / f["path"]).read_bytes() for f in data["files"]}
    bundle = AnalysisBundle.model_validate(data)
    with pytest.raises(ValueError, match="fingerprint"):
        validate_artifact(bundle, originals | {"main.py": b"changed"})
    with pytest.raises(ValueError, match="inventory"):
        validate_artifact(bundle, {})
    ref = fact(data, "DATA_ASSIGNMENT")["attrs"]["value"]["source"]
    ref["startLine"] = ref["endLine"] = 1
    with pytest.raises(ValueError, match="coordinates"):
        validate_artifact(AnalysisBundle.model_validate(data), originals)


def test_unknown_or_out_of_bounds_source(data):
    ref = fact(data, "DATA_ASSIGNMENT")["source"]
    ref["endByte"] = 99999
    with pytest.raises(ValueError, match="outside file"):
        check(data)
    ref["file"] = "unknown"
    with pytest.raises(ValueError, match="unknown evidence file"):
        check(data)


def test_graph_fingerprint_is_checked():
    data = json.loads((CONTRACT_DIR / "sample-graph.json").read_bytes())
    data["enrichmentVersion"] += "-changed"
    with pytest.raises(ValueError, match="fingerprint"):
        validate_artifact(GraphSnapshot.model_validate(data))


def test_diagnostics_reject_multiline_text():
    with pytest.raises(ValidationError):
        Diagnostic(code="syntax", severity="warning", message="first\nraw source")


def test_non_json_numeric_literal_is_not_coerced():
    with pytest.raises(ValidationError):
        LiteralAttrs(literalKind="number", redacted=False, value=Decimal("0.1"))
