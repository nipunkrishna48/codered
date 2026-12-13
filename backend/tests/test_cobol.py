"""COBOL support: legacy analyzer parser, SynthLM parser, runbook detection."""

from __future__ import annotations

from pathlib import Path

from app.services.parser import parse_cobol_file, parse_source_file
from app.synthlm.parser import parse_cobol
from app.synthlm.runbook import build_runbook

FREE = """\
       IDENTIFICATION DIVISION.
       PROGRAM-ID. HELLODX.
       ENVIRONMENT DIVISION.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       COPY CONFDATA.
       01 WS-NAME PIC X(20) VALUE "WORLD".
       PROCEDURE DIVISION.
       MAIN-PARA.
           PERFORM GREET-PARA
           CALL "SYSTEM" USING WS-NAME
           STOP RUN.
       GREET-PARA.
           DISPLAY "HELLO " WS-NAME
           .
       END PROGRAM HELLODX.
"""

FIXED = """\
000100 IDENTIFICATION DIVISION.
000200 PROGRAM-ID. FIXEDX.
000300 DATA DIVISION.
000400 WORKING-STORAGE SECTION.
000500 01 WS-X PIC X(5).
000600 PROCEDURE DIVISION.
000700 MAIN-PARA.
000800     PERFORM SUB-PARA.
000900     STOP RUN.
001000 SUB-PARA.
001100     DISPLAY "X".
001200     .
"""


def test_legacy_parser_free_format():
    pf = parse_cobol_file("hello.cbl", FREE, len(FREE))
    names = {s.name: s.kind for s in pf.symbols}

    assert names["HELLODX"] == "class"
    assert names["MAIN-PARA"] == "function"
    assert names["GREET-PARA"] == "function"
    assert pf.is_entry_point is True
    assert [i.module for i in pf.imports] == ["CONFDATA"]

    main_para = next(s for s in pf.symbols if s.name == "MAIN-PARA")
    called = {c.name for c in main_para.calls}
    assert "GREET-PARA" in called
    assert "SYSTEM" in called
    assert main_para.line_end > main_para.line_start


def test_legacy_parser_fixed_format():
    pf = parse_cobol_file("fixed.cob", FIXED, len(FIXED))
    names = {s.name for s in pf.symbols}

    assert "FIXEDX" in names
    assert "MAIN-PARA" in names
    assert "SUB-PARA" in names
    assert pf.is_entry_point is True


def test_legacy_parser_routes_by_extension(tmp_path):
    path = tmp_path / "hello.cbl"
    path.write_text(FREE, encoding="utf-8")
    pf = parse_source_file("hello.cbl", path)

    assert pf is not None and pf.language == "COBOL"
    assert pf.parse_method == "cobol_regex"
    assert pf.symbols


def test_synthlm_parser_symbols_calls_imports():
    parsed = parse_cobol("hello.cbl", FREE)
    kinds = {s["name"]: s["kind"] for s in parsed["symbols"]}

    assert kinds["HELLODX"] == "program"
    assert kinds["MAIN-PARA"] == "paragraph"
    assert "CONFDATA" in parsed["imports"]
    called = {c[0] for c in parsed["calls"]}
    assert "GREET-PARA" in called and "SYSTEM" in called
    inside = {c[0]: c[3] for c in parsed["calls"]}
    assert inside["GREET-PARA"] == "MAIN-PARA"


def test_runbook_emits_gnu_cobol_commands(tmp_path):
    (tmp_path / "main.cob").write_text(FREE, encoding="utf-8")
    (tmp_path / "fixed.cob").write_text(FIXED, encoding="utf-8")

    runbook = build_runbook(str(tmp_path))
    cmds = {c["cmd"] for c in runbook["commands"]}

    assert "cobc -x -free main.cob -o main" in cmds
    assert "cobc -x fixed.cob -o fixed" in cmds
    assert "./main" in cmds


def test_canonical_pipeline_extracts_cobol_nodes_and_resolves_edges(tmp_path):
    from app.analysis.options import AnalysisOptions
    from app.analysis.pipeline import analyze_repository_indexed

    (tmp_path / "main.cbl").write_text(FREE, encoding="utf-8")
    (tmp_path / "confdata.cpy").write_text(
        "       01 WS-CONF PIC X(10) VALUE 'CONF'.\n", encoding="utf-8")

    bundle = analyze_repository_indexed(tmp_path, AnalysisOptions()).bundle

    main = next(f for f in bundle.files if f.path.endswith("main.cbl"))
    assert main.parseStatus == "parsed"

    functions = {n.name for n in bundle.nodes if n.type == "FUNCTION"}
    assert {"MAIN-PARA", "GREET-PARA"} <= functions
    modules = {n.name for n in bundle.nodes if n.type == "MODULE"}
    assert "HELLODX" in modules

    by_id = {n.id: n for n in bundle.nodes}
    calls = [e for e in bundle.edges if e.type == "CALLS" and e.status == "resolved"]
    call_pairs = {(by_id[e.sourceId].name, by_id[e.targetId].name) for e in calls}
    assert ("MAIN-PARA", "GREET-PARA") in call_pairs

    imports = [e for e in bundle.edges if e.type == "IMPORTS" and e.status == "resolved"]
    assert imports, "COPY should resolve to the copybook file"
    targets = {by_id[e.targetId].source.file for e in imports}
    assert any(t.endswith("confdata.cpy") for t in targets)


def test_canonical_cross_program_call_resolves_to_program(tmp_path):
    from app.analysis.options import AnalysisOptions
    from app.analysis.pipeline import analyze_repository_indexed

    (tmp_path / "main.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. CALLERX.\n"
        "       PROCEDURE DIVISION.\n"
        "       MAIN-PARA.\n"
        "           CALL \"OTHER-PROG\".\n"
        "           STOP RUN.\n", encoding="utf-8")
    (tmp_path / "other.cbl").write_text(
        "       IDENTIFICATION DIVISION.\n"
        "       PROGRAM-ID. OTHER-PROG.\n"
        "       PROCEDURE DIVISION.\n"
        "       OTHER-PARA.\n"
        "           DISPLAY \"HI\".\n", encoding="utf-8")

    bundle = analyze_repository_indexed(tmp_path, AnalysisOptions()).bundle
    by_id = {n.id: n for n in bundle.nodes}
    calls = [e for e in bundle.edges if e.type == "CALLS" and e.status == "resolved"]
    pairs = {(by_id[e.sourceId].name, by_id[e.targetId].name, by_id[e.targetId].type) for e in calls}
    assert ("MAIN-PARA", "OTHER-PROG", "MODULE") in pairs


def test_citation_must_support_the_claim(tmp_path):
    from app.synthlm.llm import verified_citations

    root = tmp_path / "repo"
    (root / "app").mkdir(parents=True)
    (root / "app" / "store.py").write_text(
        "class LedgerRepository:\n"
        "    def save_ledger(self, entry):\n"
        "        return entry\n", encoding="utf-8")
    index = {"root": str(root), "files": [{"rel": "app/store.py", "loc": 3}]}

    bad = verified_citations(
        "`app/store.py:2` creates quantum blockchain tables for personas and reactions.",
        index)
    assert bad and bad[0]["ok"] is False
    assert "support" in bad[0]["reason"]

    good = verified_citations(
        "`app/store.py:2` defines save_ledger, which returns the entry it was given.",
        index)
    assert good and good[0]["ok"] is True
