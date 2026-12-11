"""Regressions at the M2/M3/M4 boundaries."""

from app.analysis.adapters import AdapterRegistry, LocalExtraction, ParseOnly
from app.analysis.definitions import file_node
from app.analysis.options import AnalysisOptions
from app.analysis.pipeline import analyze_repository, analyze_repository_indexed


def test_overload_reorder_and_parameter_rename(tmp_path):
    path = tmp_path / "W.java"
    path.write_text("class W { void f(int x[]){} int f(String... x){return 1;} }")
    before = analyze_repository_indexed(tmp_path).index
    path.write_text("class W { long f(String ... x){return 1;} void f(int[] renamed){} }")
    after = analyze_repository_indexed(tmp_path).index
    first = {n.attrs.signature: n.id for n in before.by_qualified_name("W.f")}
    assert first == {n.attrs.signature: n.id for n in after.by_qualified_name("W.f")}
    assert set(first) == {"f(int[])", "f(String...)"}
    assert before.children_of(first["f(String...)"])[0].id == after.children_of(first["f(String...)"])[0].id
    assert len({before.scope_of(n.id) for n in before.by_name("x")}) == 2


def test_lexical_blocks_do_not_leak(tmp_path):
    (tmp_path / "x.js").write_text("function f(){ {let x; var shared; use(x);} {let x; use(x);} }")
    (tmp_path / "W.java").write_text("class W { void f(){ {int x; use(x);} {int x; use(x);} } }")
    result = analyze_repository_indexed(tmp_path)
    index = result.index
    variables = index.by_name("x")
    assert len({index.scope_of(n.id) for n in variables}) == len(variables) == 4
    for node in variables:
        assert index.by_scope(index.scope_of(node.id)) == [node]
        calls = [f for f in result.bundle.facts if f.source.file == node.source.file
                 and f.attrs.extensions["lexicalBlockRanges"] == node.attrs.extensions["lexicalBlockRanges"]]
        assert len(calls) == 1 and calls[0].attrs.callee == "use"
    shared, = index.by_name("shared")
    assert index.scope_of(shared.id)[-1] == "f"


def test_signature_trivia_and_bound_function_expression(tmp_path):
    p = tmp_path / "x.ts"
    p.write_text("const fn = function inner(x: string|number){return inner(x);}; const id = x => x;")
    before = analyze_repository_indexed(tmp_path).index
    p.write_text(p.read_text().replace("string|number", "string /* trivia */ | number"))
    after = analyze_repository_indexed(tmp_path).index
    fn, = after.by_name("fn")
    assert before.by_name("fn")[0].id == fn.id and fn.attrs.extensions["expressionName"] == "inner"
    assert after.by_qualified_name("id.x")[0].type == "PARAMETER"


def test_python_bindings_bom_crlf_and_exact_site(tmp_path):
    data = """top = 0
class C:
    def method(this, café):
        global top
        top = 2
        café = 1
        this.field = café
        def nested(self):
            nonlocal café
            café = use(café)
            self.wrong = 3
    @staticmethod
    def static(self):
        self.also_wrong = 4
""".replace("\n", "\r\n").encode("utf-8-sig")
    (tmp_path / "x.py").write_bytes(data)
    r = analyze_repository_indexed(tmp_path)
    assert {n.qualifiedName for n in r.index.by_name("top")} == {"x.top"}
    assert [n.type for n in r.index.by_name("café")] == ["PARAMETER"]
    assert not r.index.by_name("wrong") and not r.index.by_name("also_wrong")
    assert r.index.by_name("field")[0].qualifiedName == "x.C.field"
    call, = (f for f in r.bundle.facts if f.kind == "CALL_SITE")
    assert data[call.source.startByte:call.source.endByte].decode() == "use(café)"
    assert call.source.startLine == call.source.endLine == 10


def test_invalid_adapter_coordinates_rejected_before_source_release(tmp_path):
    class WrongLine(ParseOnly):
        name = "wrong_line"

        def extract(self, parsed, queries):
            node = file_node(parsed.source, parsed.record.language)
            node.source.endLine = 1
            return LocalExtraction(nodes=[node])

    registry = AdapterRegistry()
    registry.register("python", "python_ast", WrongLine())
    (tmp_path / "x.py").write_text("x = 1\ny = 1\n")
    r = analyze_repository_indexed(tmp_path, adapters=registry)
    assert [n.type for n in r.bundle.nodes] == ["FILE"]
    assert r.inventory.diagnostic_counts == {"ADAPTER_FAILURE": 1}
    assert r.inventory.files[0].adapter == "parse_only"
    assert all(c.status == "unsupported" for c in r.bundle.capabilities if c.name != "parsing")


def test_even_zero_detail_budget_exposes_incomplete_inventory(tmp_path):
    (tmp_path / "x.py").write_text("v=1")
    b = analyze_repository(tmp_path, AnalysisOptions(max_files=0, max_diagnostics=0))
    assert not b.files
    assert [d.code for d in b.diagnostics] == ["DIAGNOSTICS_SUPPRESSED", "NO_SUPPORTED_SOURCES"]
    assert b.diagnostics[0].attrs == {"count": 1, "truncated": True, "diagnosticCounts": {"FILE_COUNT_LIMIT": 1}}
