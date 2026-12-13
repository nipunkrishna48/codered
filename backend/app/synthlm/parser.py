"""Symbol and call extraction.

tree-sitter for Python, JavaScript, TypeScript and TSX. Regex fallback for the
rest (Java, Go, COBOL, ...). Every symbol keeps exact 1-based line numbers so
answers can be cited and verified.
"""
# synthLM — made by deeptech760-stack
from __future__ import annotations

import re
from functools import lru_cache

try:
    from tree_sitter import Language, Parser, Query, QueryCursor
except Exception:  # pragma: no cover - parser is optional at import time
    Language = Parser = Query = QueryCursor = None  # type: ignore

PY_QUERY = """
(function_definition name: (identifier) @name parameters: (parameters) @params) @def
(class_definition name: (identifier) @name) @def
(import_statement name: (dotted_name) @imp)
(import_from_statement module_name: (dotted_name) @imp)
(call function: (identifier) @call)
(call function: (attribute attribute: (identifier) @call))
"""

JS_QUERY = """
(function_declaration name: (identifier) @name parameters: (formal_parameters) @params) @def
(method_definition name: (property_identifier) @name parameters: (formal_parameters) @params) @def
(class_declaration name: (identifier) @name) @def
(variable_declarator name: (identifier) @name value: (arrow_function parameters: (formal_parameters) @params)) @def
(variable_declarator name: (identifier) @name value: (function_expression parameters: (formal_parameters) @params)) @def
(import_statement source: (string) @imp)
(call_expression function: (identifier) @call)
(call_expression function: (member_expression property: (property_identifier) @call))
"""

# The TypeScript grammar names a class with (type_identifier), so the JS query is
# invalid there; one wrong field makes Query() throw and the whole file falls back
# to regex, which has no TypeScript rule at all.
TS_QUERY = """
(function_declaration name: (identifier) @name parameters: (formal_parameters) @params) @def
(generator_function_declaration name: (identifier) @name parameters: (formal_parameters) @params) @def
(method_definition name: (property_identifier) @name parameters: (formal_parameters) @params) @def
(class_declaration name: (type_identifier) @name) @def
(abstract_class_declaration name: (type_identifier) @name) @def
(interface_declaration name: (type_identifier) @name) @def
(enum_declaration name: (identifier) @name) @def
(variable_declarator name: (identifier) @name value: (arrow_function parameters: (formal_parameters) @params)) @def
(variable_declarator name: (identifier) @name value: (function_expression parameters: (formal_parameters) @params)) @def
(import_statement source: (string) @imp)
(call_expression function: (identifier) @call)
(call_expression function: (member_expression property: (property_identifier) @call))
"""

TYPE_KINDS = {"class_declaration", "class_definition", "abstract_class_declaration",
              "interface_declaration", "enum_declaration"}


@lru_cache(maxsize=8)
def _parser_for(lang: str):
    if Parser is None:
        return None
    try:
        if lang == "python":
            import tree_sitter_python as mod
            language = Language(mod.language())
            query = PY_QUERY
        elif lang in ("javascript",):
            import tree_sitter_javascript as mod
            language = Language(mod.language())
            query = JS_QUERY
        elif lang == "typescript":
            import tree_sitter_typescript as mod
            language = Language(mod.language_typescript())
            query = TS_QUERY
        elif lang == "tsx":
            import tree_sitter_typescript as mod
            language = Language(mod.language_tsx())
            query = TS_QUERY
        else:
            return None
        return Parser(language), Query(language, query)
    except Exception:
        return None


def _line(node) -> int:
    return node.start_point[0] + 1


def _end_line(node) -> int:
    return node.end_point[0] + 1


def _signature(src_lines: list[str], start: int, params_text: str | None) -> str:
    """First meaningful line of the definition, trimmed."""
    line = src_lines[start - 1].strip() if 0 < start <= len(src_lines) else ""
    if params_text:
        return line[:160]
    return line[:160]


def parse_with_treesitter(rel: str, lang: str, source: str) -> dict | None:
    got = _parser_for(lang)
    if not got:
        return None
    parser, query = got
    tree = parser.parse(source.encode("utf-8"))
    src_lines = source.splitlines()
    symbols: list[dict] = []
    imports: list[str] = []
    calls: list[tuple[str, int, int, str]] = []  # name, start_line, end_line, inside symbol name

    for _pattern, caps in QueryCursor(query).matches(tree.root_node):
        defs = caps.get("def") or []
        if defs:
            node = defs[0]
            name_nodes = caps.get("name") or []
            name = name_nodes[0].text.decode("utf-8", "replace") if name_nodes else "<anonymous>"
            kind = "class" if node.type in TYPE_KINDS else "function"
            params = None
            if caps.get("params"):
                params = caps["params"][0].text.decode("utf-8", "replace")
            start, end = _line(node), _end_line(node)
            symbols.append({
                "name": name,
                "kind": kind,
                "start": start,
                "end": end,
                "signature": _signature(src_lines, start, params),
            })
        for n in caps.get("imp") or []:
            imports.append(n.text.decode("utf-8", "replace").strip("'\" "))
        for n in caps.get("call") or []:
            calls.append((n.text.decode("utf-8", "replace"), _line(n), _end_line(n), ""))

    # attach calls to the innermost enclosing symbol
    for i, (cname, cstart, _cend, _x) in enumerate(calls):
        best = None
        for s in symbols:
            if s["start"] <= cstart <= s["end"]:
                if best is None or (s["end"] - s["start"]) < (best["end"] - best["start"]):
                    best = s
        calls[i] = (cname, cstart, _cend, best["name"] if best else "<module>")

    return {"symbols": symbols, "imports": imports, "calls": calls}


_COBOL_KEYWORDS = {
    "END", "EXIT", "STOP", "CONTINUE", "PERFORM", "CALL", "GO", "IF", "ELSE",
    "END-IF", "EVALUATE", "WHEN", "OTHER", "END-EVALUATE", "END-PERFORM", "END-CALL",
}


def _cobol_code_lines(source: str) -> list[str]:
    """Strip fixed-format sequence area / indicator column and *> comments."""
    out = []
    for line in source.splitlines():
        if len(line) > 7 and re.fullmatch(r"[0-9 ]{6}", line[:6]) and line[6] in " */":
            if line[6] in "*/":
                out.append("")
                continue
            code = line[7:72]
        else:
            code = line
        marker = code.find("*>")
        if marker >= 0:
            code = code[:marker]
        out.append(code.rstrip())
    return out


def parse_cobol(rel: str, source: str) -> dict:
    """COBOL symbols (program/section/paragraph) and PERFORM/CALL/COPY edges."""
    lines = _cobol_code_lines(source)
    symbols: list[dict] = []
    imports: list[str] = []
    calls: list[tuple] = []

    program_re = re.compile(r"^\s*(?:PROGRAM-ID|CLASS-ID)\.\s*([A-Za-z0-9_-]+)", re.I)
    section_re = re.compile(r"^\s*([A-Za-z][\w-]*)\s+SECTION\.?", re.I)
    paragraph_re = re.compile(r"^\s*([A-Za-z][\w-]*)\.\s*$")
    copy_re = re.compile(r"\bCOPY\s+(?:\"([^\"]+)\"|'([^']+)'|([\w-]+))", re.I)
    call_re = re.compile(r"\bCALL\s+(?:\"([^\"]+)\"|'([^']+)'|([A-Za-z][\w-]*))", re.I)
    goto_re = re.compile(r"\bGO\s+TO\s+([A-Za-z][\w-]*)", re.I)
    verb_re = re.compile(r"\bPERFORM\b", re.I)

    program_name = None
    in_procedure = False
    inside = "module"

    for idx, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        if re.search(r"\bPROCEDURE\s+DIVISION\b", line, re.I):
            in_procedure = True

        pm = program_re.match(line)
        if pm:
            program_name = pm.group(1)
            symbols.append({"name": program_name, "kind": "program", "start": idx, "end": idx,
                            "signature": line.strip()[:160]})
            inside = program_name
            continue

        if in_procedure:
            sm = section_re.match(line)
            if sm and sm.group(1).upper() not in _COBOL_KEYWORDS:
                symbols.append({"name": sm.group(1), "kind": "section", "start": idx, "end": idx,
                                "signature": line.strip()[:160]})
                inside = sm.group(1)
                continue
            gm = paragraph_re.match(line)
            if gm and gm.group(1).upper() not in _COBOL_KEYWORDS:
                symbols.append({"name": gm.group(1), "kind": "paragraph", "start": idx, "end": idx,
                                "signature": line.strip()[:160]})
                inside = gm.group(1)
                continue

        for m in copy_re.finditer(line):
            target = m.group(1) or m.group(2) or m.group(3)
            if target:
                imports.append(target)

        for m in verb_re.finditer(line):
            rest = line[m.end():].strip()
            tokens = re.findall(r"[A-Za-z][\w-]*|\S+", rest)
            if not tokens or tokens[0].upper() in {"UNTIL", "VARYING", "WITH", "TIMES"}:
                continue
            targets = [tokens[0]]
            if len(tokens) > 2 and tokens[1].upper() in {"THRU", "THROUGH"}:
                targets.append(tokens[2])
            for target in targets:
                calls.append((target, idx, idx, inside))

        for m in call_re.finditer(line):
            target = m.group(1) or m.group(2) or m.group(3)
            if target:
                calls.append((target, idx, idx, inside))

        for m in goto_re.finditer(line):
            if m.group(1).upper() != "DEPENDING":
                calls.append((m.group(1), idx, idx, inside))

    ordered = sorted(symbols, key=lambda s: s["start"])
    for i, sym in enumerate(ordered):
        sym["end"] = (ordered[i + 1]["start"] - 1) if i + 1 < len(ordered) else max(len(lines), sym["start"])
    return {"symbols": symbols, "imports": imports, "calls": calls}


# ----------------------------- regex fallback -----------------------------

RE_BY_LANG = {
    "java": re.compile(r"^\s*(?:public|private|protected|static|final|abstract|\s)*"
                       r"(?:class|interface|enum|record)\s+(\w+)|^\s*(?:public|private|protected|static|final|synchronized|\s)+"
                       r"[\w<>\[\], .]+\s+(\w+)\s*\([^;]*$", re.M),
    "go": re.compile(r"^func\s+(?:\([^)]*\)\s*)?(\w+)\s*\(|^type\s+(\w+)\s+(?:struct|interface)", re.M),
    "cobol": re.compile(r"^\s*(?:PROGRAM-ID|CLASS-ID)\.\s*([\w-]+)|^\s*([\w-]+)\s+SECTION\.", re.M | re.I),
    "ruby": re.compile(r"^\s*def\s+(?:self\.)?(\w+[?!=]?)|^\s*class\s+(\w+)", re.M),
    "php": re.compile(r"^\s*(?:public|private|protected|static|\s)*function\s+(\w+)|^\s*class\s+(\w+)", re.M),
    "rust": re.compile(r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)|^\s*(?:pub\s+)?struct\s+(\w+)", re.M),
    "csharp": re.compile(r"^\s*(?:public|private|protected|internal|static|partial|\s)*"
                         r"(?:class|interface|record)\s+(\w+)", re.M),
    # Inline <script> in HTML pages (single-file web apps/games): JS functions.
    "html": re.compile(r"function\s+(\w+)\s*\(|(\w+)\s*=\s*function\b|const\s+(\w+)\s*=\s*\("),
}

IMPORT_RES = [
    re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)", re.M),
    re.compile(r"^\s*#include\s+[<\"]([^>\"]+)", re.M),
    re.compile(r"^\s*use\s+([\w:]+)", re.M),
    re.compile(r"require\s*\(?['\"]([^'\"]+)", re.M),
]


def parse_with_regex(rel: str, lang: str, source: str) -> dict:
    src_lines = source.splitlines()
    symbols: list[dict] = []
    pat = RE_BY_LANG.get(lang)
    if pat:
        for m in pat.finditer(source):
            name = next((g for g in m.groups() if g), None)
            if not name:
                continue
            start = source[: m.start()].count("\n") + 1
            kind = "class" if re.search(r"class|interface|struct|PROGRAM-ID|SECTION", m.group(0), re.I) else "function"
            # extend to the next blank line at same-or-less indentation, capped at 60 lines
            end = start
            base_indent = len(src_lines[start - 1]) - len(src_lines[start - 1].lstrip())
            for j in range(start, min(len(src_lines), start + 60)):
                line = src_lines[j]
                if not line.strip():
                    continue
                indent = len(line) - len(line.lstrip())
                if indent <= base_indent and j > start:
                    break
                end = j + 1
            symbols.append({
                "name": name, "kind": kind, "start": start, "end": max(end, start),
                "signature": src_lines[start - 1].strip()[:160],
            })
    imports: list[str] = []
    for rx in IMPORT_RES:
        imports.extend(m.group(1) for m in rx.finditer(source))
    # HTML pages carry their JS inline; extract call sites between the
    # functions defined in the same file so callers/impact work there too.
    calls: list[tuple] = []
    if lang == "html" and symbols:
        defined = {s["name"] for s in symbols}
        def_starts = {(s["name"], s["start"]) for s in symbols}
        for m in re.finditer(r"\b(\w+)\s*\(", source):
            name = m.group(1)
            if name not in defined:
                continue
            line = source[: m.start()].count("\n") + 1
            if (name, line) in def_starts:
                continue
            inside = next((s["name"] for s in reversed(symbols)
                           if s["start"] < line or (s["start"] == line and s["name"] != name)),
                          "module")
            if inside != name:
                calls.append((name, line, line, inside))
    return {"symbols": symbols, "imports": imports, "calls": calls}


def parse_file(rel: str, lang: str, source: str) -> dict:
    parsed = None
    if lang == "cobol":
        parsed = parse_cobol(rel, source)
    if lang in ("python", "javascript", "typescript", "tsx"):
        parsed = parse_with_treesitter(rel, lang, source)
    if parsed is None:
        parsed = parse_with_regex(rel, lang, source)
    parsed.setdefault("symbols", [])
    parsed.setdefault("imports", [])
    parsed.setdefault("calls", [])
    return parsed
