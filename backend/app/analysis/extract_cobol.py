"""COBOL local extraction: programs, paragraphs, PERFORM/CALL/COPY sites.

Regex subset over original bytes (see syntax.CobolRegex). Names are
upper-cased because COBOL identifiers are case-insensitive. Spans are exact
original-byte ranges via SourceBytes.span, like every other extractor.
"""

import re

from .definitions import Builder
from .identity import file_id
from .syntax import CobolSyntax

TESTED_CONSTRUCTS = ["program_id", "section", "paragraph", "perform", "call", "copy", "go_to"]

_KEYWORDS = {
    "END", "EXIT", "STOP", "CONTINUE", "PERFORM", "CALL", "GO", "IF", "ELSE",
    "END-IF", "EVALUATE", "WHEN", "OTHER", "END-EVALUATE", "END-PERFORM", "END-CALL",
}
_PROGRAM = re.compile(r"^\s*(?:PROGRAM-ID|CLASS-ID)\.\s*([A-Za-z0-9_-]+)", re.I)
_SECTION = re.compile(r"^\s*([A-Za-z][\w-]*)\s+SECTION\.?", re.I)
_PARAGRAPH = re.compile(r"^\s*([A-Za-z][\w-]*)\.\s*$")
_PROCEDURE = re.compile(r"\bPROCEDURE\s+DIVISION\b", re.I)
_COPY = re.compile(r"\bCOPY\s+(?:\"([^\"]+)\"|'([^']+)'|([\w-]+))", re.I)
_CALL = re.compile(r"\bCALL\s+(?:\"([^\"]+)\"|'([^']+)'|([A-Za-z][\w-]*))", re.I)
_GOTO = re.compile(r"\bGO\s+TO\s+([A-Za-z][\w-]*)", re.I)
_PERFORM = re.compile(r"\bPERFORM\b", re.I)


def _line_code(raw: str) -> tuple[str, int]:
    """Return (code_text, char_offset) for one raw line (fixed-format aware)."""
    if len(raw) > 7 and re.fullmatch(r"[0-9 ]{6}", raw[:6]) and raw[6] in " */":
        if raw[6] in "*/":
            return "", 7
        return raw[7:72], 7
    marker = raw.find("*>")
    return (raw[:marker] if marker >= 0 else raw), 0


def extract_cobol(parsed):
    """Return (LocalExtraction, site_events).

    site_events: (kind, owner_id, ref, payload) where kind is "call"/"import"
    and payload carries callee/module plus syntax/section details. The adapter
    turns events into CALL_SITE/IMPORT_SITE facts via analysis.sites.Sites.
    """
    payload: CobolSyntax = parsed.payload
    source = payload.source
    raws = payload.text.split("\n")
    starts = source.line_starts
    infos = []
    for i, raw in enumerate(raws):
        if i >= len(starts):
            break
        code, offset = _line_code(raw)
        infos.append((raw, code, offset))

    def span(line_i: int, a: int, b: int):
        raw, _code, offset = infos[line_i]
        base = starts[line_i]
        return source.span(base + len(raw[: offset + a].encode()),
                           base + len(raw[: offset + b].encode()))

    def line_end_byte(line_i: int) -> int:
        return starts[line_i + 1] if line_i + 1 < len(starts) else len(source.data)

    # Pass 1: headers (for paragraph ranges) and division tracking.
    headers = []  # (line_i, kind, name_upper, name_match)
    in_procedure = False
    for i, (_raw, code, _off) in enumerate(infos):
        if not code.strip():
            continue
        if _PROCEDURE.search(code):
            in_procedure = True
        pm = _PROGRAM.match(code)
        if pm:
            headers.append((i, "program", pm.group(1).upper(), pm))
            continue
        if in_procedure:
            sm = _SECTION.match(code)
            if sm and sm.group(1).upper() not in _KEYWORDS:
                headers.append((i, "section", sm.group(1).upper(), sm))
                continue
            gm = _PARAGRAPH.match(code)
            if gm and gm.group(1).upper() not in _KEYWORDS:
                headers.append((i, "paragraph", gm.group(1).upper(), gm))

    header_by_line = {h[0]: h for h in headers}
    header_lines = sorted(header_by_line)

    def paragraph_range(line_i: int):
        nxt = next((h for h in header_lines if h > line_i), None)
        end_byte = starts[nxt] if nxt is not None else len(source.data)
        raw, _code, offset = infos[line_i]
        start_byte = starts[line_i] + len(raw[:offset].encode())
        return source.span(start_byte, end_byte)

    builder = Builder(source, "COBOL")
    events = []
    fid = file_id(source.path)
    module_node = None
    current_program = None
    current_section = None
    owner_id = fid

    for i, (_raw, code, offset) in enumerate(infos):
        if not code.strip():
            continue

        header = header_by_line.get(i)
        if header is not None:
            _line_i, kind, name, _m = header
            if kind == "program":
                current_program = name
                current_section = None
                module_node = builder.add(
                    "MODULE", name, name, fid, source.span(0, len(source.data)),
                    "program_id", [], [name], [name],
                    signature_text=f"PROGRAM-ID. {name}")
                owner_id = module_node.id
                continue
            if kind == "section":
                current_section = name
                continue
            qualified_parts = [p for p in (current_program, current_section, name) if p]
            node = builder.add(
                "FUNCTION", name, ".".join(qualified_parts),
                module_node.id if module_node else fid,
                paragraph_range(i), "paragraph",
                [p for p in (current_program, current_section) if p],
                qualified_parts, [],
                signature_text=code.strip()[:80])
            owner_id = node.id
            continue

        for m in _COPY.finditer(code):
            target = m.group(1) or m.group(2) or m.group(3)
            if target:
                events.append(("import", owner_id, span(i, m.start(), m.end()),
                               {"module": target.upper(), "syntax": "copy"}))

        for m in _PERFORM.finditer(code):
            rest = code[m.end():].strip()
            tokens = re.findall(r"[A-Za-z][\w-]*|\S+", rest)
            if not tokens:
                continue
            if tokens[0].upper() in {"UNTIL", "VARYING", "WITH", "TIMES"}:
                continue
            targets = [(tokens[0], m.end())]
            pos = 1
            if pos + 1 < len(tokens) and tokens[pos].upper() in {"THRU", "THROUGH"}:
                targets.append((tokens[pos + 1], m.end()))
                pos += 2
            section = None
            if pos + 1 < len(tokens) and tokens[pos].upper() in {"IN", "OF"}:
                section = tokens[pos + 1].upper()
            for target, _pos in targets:
                ref = span(i, m.start(), m.end())
                events.append(("call", owner_id, ref,
                               {"callee": target.upper(), "syntax": "perform",
                                "section": section}))

        for m in _CALL.finditer(code):
            target = m.group(1) or m.group(2) or m.group(3)
            if target:
                events.append(("call", owner_id, span(i, m.start(), m.end()),
                               {"callee": target.upper(), "syntax": "call", "section": None}))

        for m in _GOTO.finditer(code):
            if m.group(1).upper() != "DEPENDING":
                events.append(("call", owner_id, span(i, m.start(), m.end()),
                               {"callee": m.group(1).upper(), "syntax": "go_to", "section": None}))

    if module_node is None and not any(n.type == "MODULE" for n in builder.nodes):
        # Copybook/fragment file: a stem-named module so COPY targets have a
        # module identity for module-level dependency reporting.
        stem = source.path.rsplit("/", 1)[-1].rsplit(".", 1)[0].upper()
        builder.add("MODULE", stem, stem, fid, source.span(0, len(source.data)),
                    "copybook", [], [stem], [stem],
                    signature_text=f"COPYBOOK {stem}")

    return builder.extraction(), events
