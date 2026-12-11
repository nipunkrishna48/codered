"""Java definition extraction over the installed Tree-sitter grammar."""

from __future__ import annotations

from .definitions import Builder, bounded_text, damaged_ranges, intersects
from .identity import file_id
from .parsers import ParseResult
from .query import QueryEngine

TESTED_CONSTRUCTS = [
    "package_declaration", "class_declaration", "interface_declaration", "enum_declaration",
    "record_declaration", "method_declaration", "constructor_declaration", "field_declaration",
    "formal_parameter", "local_variable_declaration", "enum_constant",
]

_TYPE_KINDS = {
    "class_declaration": ("CLASS", "class_declaration"),
    "interface_declaration": ("INTERFACE", "interface_declaration"),
    "enum_declaration": ("CLASS", "enum_declaration"),
    "record_declaration": ("CLASS", "record_declaration"),
    "annotation_type_declaration": ("INTERFACE", "annotation_type_declaration"),
}


class _Scope:
    def __init__(self, kind: str, owner_id: str, lexical: list[str]):
        self.kind = kind  # file | type | method
        self.owner_id = owner_id
        self.lexical = lexical


class _JavaExtractor:
    def __init__(self, parsed: ParseResult):
        self.parsed = parsed
        self.builder = Builder(parsed.source, "Java")
        self.damaged = damaged_ranges(parsed.recovery_regions)
        self.package: list[str] = []

    def _text(self, node) -> str:
        return self.parsed.source.data[node.start_byte:node.end_byte].decode("utf-8", "replace")

    def _ref(self, node):
        return self.builder.span(node.start_byte, node.end_byte)

    def _damaged(self, node) -> bool:
        return intersects(node.start_byte, node.end_byte, self.damaged)

    def _collapsed(self, node) -> str | None:
        return bounded_text(self._text(node), 256) if node is not None else None

    def _modifiers(self, node) -> dict:
        extensions: dict = {}
        modifiers = None
        for child in node.named_children:
            if child.type == "modifiers":
                modifiers = child
                break
        if modifiers is None:
            return extensions
        keywords, annotations = [], []
        for child in modifiers.children:
            if child.type in {"marker_annotation", "annotation"}:
                name_node = child.child_by_field_name("name")
                if name_node is not None:
                    text = bounded_text(self._text(name_node), 128)
                    if text:
                        annotations.append(text)
            elif not child.is_named:
                keywords.append(child.text.decode("utf-8", "replace"))
        if keywords:
            extensions["modifiers"] = keywords[:16]
        if annotations:
            extensions["annotations"] = annotations[:8]
        return extensions

    def _type_params(self, node) -> list[str]:
        holder = node.child_by_field_name("type_parameters")
        if holder is None:
            return []
        out = []
        for child in holder.named_children:
            text = bounded_text(self._text(child), 128)
            if text:
                out.append(text)
        return out[:16]

    def _qualified(self, lexical: list[str]) -> str:
        return ".".join([*self.package, *lexical])

    def run(self):
        tree = self.parsed.payload
        package_node = None
        for child in tree.root_node.named_children:
            if child.type == "package_declaration" and not self._damaged(child):
                scoped = next((part for part in child.named_children
                               if part.type in {"identifier", "scoped_identifier"}), None)
                text = self._collapsed(scoped) if scoped is not None else ""
                self.package = text.split(".") if text else []
                package_node = self.builder.add(
                    "PACKAGE", text or "", text or "", file_id(self.parsed.source.path),
                    self._ref(child), "package_declaration", [], [], [],
                    extensions=dict(self._modifiers(child)),
                )
        owner = package_node.id if package_node is not None else file_id(self.parsed.source.path)
        scope = _Scope("file", owner, [])
        self._visit_children(tree.root_node, scope)
        return self.builder.extraction()

    def _visit_children(self, node, scope: _Scope) -> None:
        for child in node.named_children:
            self._visit(child, scope)

    def _visit(self, node, scope: _Scope) -> None:
        ntype = node.type
        if ntype in {"class_body", "lambda_expression"}:
            return  # Anonymous executable/type scopes have no emitted owner.
        if ntype == "block":
            with self.builder.block(scope.owner_id, self._ref(node)):
                self._visit_children(node, scope)
            return
        if ntype == "package_declaration":
            return  # Already emitted in run().
        if ntype in _TYPE_KINDS:
            self._type_decl(node, scope)
            return
        if ntype == "method_declaration":
            self._method(node, scope, is_constructor=False)
            return
        if ntype == "constructor_declaration":
            self._method(node, scope, is_constructor=True)
            return
        if ntype == "field_declaration":
            self._fields(node, scope)
            return
        if ntype == "local_variable_declaration":
            self._locals(node, scope)
            return
        if ntype == "enum_constant":
            return  # Emitted by the enum handler from the enum body.
        for child in node.named_children:
            self._visit(child, scope)

    def _type_decl(self, node, scope: _Scope) -> None:
        if self._damaged(node):
            return
        kind, construct = _TYPE_KINDS[node.type]
        name_node = node.child_by_field_name("name")
        if name_node is None:
            return
        name = self._text(name_node)
        lexical = [*scope.lexical, name]
        namespace = [*self.package, *scope.lexical]
        extensions = dict(self._modifiers(node))
        type_params = self._type_params(node)
        if type_params:
            extensions["typeParameters"] = type_params
        superclass = node.child_by_field_name("superclass")
        if superclass is not None:
            types = [self._collapsed(c) for c in superclass.named_children]
            joined = ", ".join(t for t in types if t)
            if joined:
                extensions["superclass"] = joined
                extensions["baseRanges"] = [self._ref(superclass.named_children[0]).model_dump()]
        interfaces = node.child_by_field_name("interfaces")
        if node.type == "interface_declaration":
            interfaces = next((c for c in node.named_children if c.type == "extends_interfaces"), None)
        if interfaces is not None:
            # Nested type_list holds the actual entries.
            flat = []
            for child in interfaces.named_children:
                if child.type == "type_list":
                    flat.extend(child.named_children)
                else:
                    flat.append(child)
            if flat:
                interface = node.type == "interface_declaration"
                extensions["baseInterfaces" if interface else "interfaces"] = [self._collapsed(c) for c in flat[:8]]
                extensions["baseRanges" if interface else "interfaceRanges"] = [self._ref(c).model_dump() for c in flat[:8]]
        created = self.builder.add(kind, name, self._qualified(lexical), scope.owner_id,
                                   self._ref(node), construct, namespace, lexical, [],
                                   extensions=extensions)
        body = node.child_by_field_name("body")
        type_scope = _Scope("type", created.id, lexical)
        if node.type == "record_declaration":
            self._record_components(node, created, lexical)
        if body is not None:
            if node.type == "enum_declaration":
                self._enum_members(body, created, lexical)
            self._visit_children(body, type_scope)

    def _record_components(self, node, owner, lexical: list[str]) -> None:
        params = node.child_by_field_name("parameters")
        if params is None:
            return
        for child in params.named_children:
            if self._damaged(child):
                continue
            name_node = child.child_by_field_name("name")
            if name_node is None:
                continue
            name = self._text(name_node)
            extensions: dict = {"recordComponent": True}
            type_node = child.child_by_field_name("type")
            if type_node is not None:
                tt = self._collapsed(type_node)
                if tt:
                    extensions["annotation"] = tt
            self.builder.add("FIELD", name, self._qualified([*lexical, name]), owner.id,
                             self._ref(child), "record_component", [*self.package, *lexical],
                             [*lexical, name], [], extensions=extensions)

    def _enum_members(self, body, owner, lexical: list[str]) -> None:
        for child in body.named_children:
            if child.type != "enum_constant" or self._damaged(child):
                continue
            name_node = child.child_by_field_name("name")
            if name_node is None:
                continue
            name = self._text(name_node)
            self.builder.add("CONSTANT", name, self._qualified([*lexical, name]), owner.id,
                             self._ref(child), "enum_constant", [*self.package, *lexical],
                             [*lexical, name], [])

    def _param_rows(self, params_node):
        rows = []
        if params_node is None:
            return rows
        for child in params_node.named_children:
            name_node = child.child_by_field_name("name")
            var_node = None
            if name_node is None:
                for sub in child.named_children:
                    if sub.type == "variable_declarator":
                        var_node = sub
                        name_node = sub.child_by_field_name("name")
                        break
            if name_node is None:
                continue
            type_node = child.child_by_field_name("type")
            if type_node is None and var_node is not None:
                type_node = next((n for n in child.named_children
                                  if n.type not in {"modifiers", "variable_declarator"}), None)
            type_text = self._type_signature(type_node) if type_node is not None else None
            dims = child.child_by_field_name("dimensions")
            if type_text and dims is not None:
                type_text += self._type_signature(dims)
            if type_text and child.type == "spread_parameter":
                type_text += "..."
            rows.append((self._text(name_node), name_node, type_text, child))
        return rows

    def _type_signature(self, node) -> str:
        if node.is_extra or node.type in {"annotation", "marker_annotation"}:
            return ""
        if not node.children:
            return self._text(node)
        return "".join(self._type_signature(child) for child in node.children)

    def _method(self, node, scope: _Scope, *, is_constructor: bool) -> None:
        if self._damaged(node):
            return
        name_node = node.child_by_field_name("name")
        if name_node is None:
            return
        name = self._text(name_node)
        lexical = [*scope.lexical, name]
        rows = self._param_rows(node.child_by_field_name("parameters"))
        tokens = [type_text or "?" for _, _, type_text, _ in rows]
        extensions = dict(self._modifiers(node))
        if is_constructor:
            extensions["constructor"] = True
        type_params = self._type_params(node)
        if type_params:
            extensions["typeParameters"] = type_params
        return_node = node.child_by_field_name("type")
        if return_node is not None and not is_constructor:
            rt = self._collapsed(return_node)
            if rt:
                extensions["returnType"] = rt
        created = self.builder.add(
            "METHOD", name, self._qualified(lexical), scope.owner_id, self._ref(node),
            "constructor_declaration" if is_constructor else "method_declaration",
            [*self.package, *scope.lexical], lexical, [t.removesuffix("...") + "[]" if t.endswith("...")
                                                     else t for t in tokens],
            signature_text=f"{name}({', '.join(tokens)})",
            extensions=extensions,
        )
        for pname, pname_node, type_text, param_node in rows:
            pext: dict = {}
            if type_text:
                pext["annotation"] = type_text[:256]
            self.builder.add("PARAMETER", pname, self._qualified([*lexical, pname]), created.id,
                             self._ref(param_node), "formal_parameter",
                             [*self.package, *lexical], [*lexical, pname], [], extensions=pext)
        body = node.child_by_field_name("body")
        if body is not None:
            self._visit_children(body, _Scope("method", created.id, lexical))

    def _fields(self, node, scope: _Scope) -> None:
        if self._damaged(node):
            return
        type_node = node.child_by_field_name("type")
        type_text = self._collapsed(type_node) if type_node is not None else None
        for child in node.named_children:
            if child.type != "variable_declarator":
                continue
            name_node = child.child_by_field_name("name")
            if name_node is None:
                continue
            name = self._text(name_node)
            lexical = [*scope.lexical, name]
            extensions = dict(self._modifiers(node))
            if type_text:
                extensions["annotation"] = type_text
            self.builder.add("FIELD", name, self._qualified(lexical), scope.owner_id,
                             self._ref(child), "field_declaration",
                             [*self.package, *scope.lexical], lexical, [], extensions=extensions)

    def _locals(self, node, scope: _Scope) -> None:
        if self._damaged(node):
            return
        type_node = node.child_by_field_name("type")
        type_text = self._collapsed(type_node) if type_node is not None else None
        for child in node.named_children:
            if child.type != "variable_declarator":
                continue
            name_node = child.child_by_field_name("name")
            if name_node is None:
                continue
            name = self._text(name_node)
            lexical = [*scope.lexical, name]
            extensions: dict = {}
            if type_text:
                extensions["annotation"] = type_text
            self.builder.add("VARIABLE", name, self._qualified(lexical), scope.owner_id,
                             self._ref(child), "local_variable_declaration",
                             [*self.package, *scope.lexical], lexical, [], extensions=extensions)
            value = child.child_by_field_name("value")
            if value is not None:
                self._visit(value, scope)


def extract_java(parsed: ParseResult, queries: QueryEngine):
    return _JavaExtractor(parsed).run()
