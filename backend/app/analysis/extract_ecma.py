"""JavaScript/JSX/TypeScript/TSX definition extraction over Tree-sitter trees."""

from __future__ import annotations

from .definitions import Builder, bounded_text, damaged_ranges, intersects
from .identity import file_id
from .sites_tree import spelling
from .parsers import ParseResult
from .query import QueryEngine

TESTED_CONSTRUCTS = [
    "function_declaration", "function_expression", "arrow_function", "class_declaration",
    "method_definition", "field_definition", "interface_declaration", "type_alias_declaration",
    "enum_declaration", "method_signature", "function_signature", "lexical_declaration",
    "export_statement", "object_method",
]

_FUNCTION_NODES = {"function_declaration", "generator_function_declaration"}
_CLASSES = {"class_declaration", "abstract_class_declaration"}


class _Scope:
    def __init__(self, kind: str, owner_id: str, lexical: list[str]):
        self.kind = kind  # module | function | class | object | block
        self.owner_id = owner_id
        self.lexical = lexical


class _EcmaExtractor:
    def __init__(self, parsed: ParseResult):
        self.parsed = parsed
        self.builder = Builder(parsed.source, parsed.record.language)
        self.damaged = damaged_ranges(parsed.recovery_regions)
        self.tree = parsed.payload

    def _text(self, node) -> str:
        return self.parsed.source.data[node.start_byte:node.end_byte].decode("utf-8", "replace")

    def _ref(self, node):
        return self.builder.span(node.start_byte, node.end_byte)

    def _damaged(self, node) -> bool:
        return intersects(node.start_byte, node.end_byte, self.damaged)

    def _keywords(self, node) -> set[str]:
        out = {child.text.decode("utf-8", "replace") for child in node.children if not child.is_named}
        for child in node.named_children:
            if child.type == "accessibility_modifier":
                out.add(self._text(child))
        return out

    def _type_text(self, node) -> str | None:
        if node is None:
            return None
        text = self._text(node).lstrip()
        if any(mark in text for mark in ('"', "'", "`", "/*", "//")):
            return None  # Keep opaque literal types/comments out of display metadata.
        if text.startswith(":"):
            text = text[1:]
        return bounded_text(text, 128)

    def run(self):
        self._visit(self.tree.root_node, _Scope("module", file_id(self.parsed.source.path), []), {})
        self._export_names()
        return self.builder.extraction()

    def _export_names(self):
        """Unambiguous, top-level `exports.x = f`, `module.exports = f`, and local ESM export lists."""
        top = {e.targetId for e in self.builder.edges if e.sourceId == file_id(self.parsed.source.path)}
        declarations = {}
        cjs = []
        loader_refs = set()
        for n in self.builder.nodes:
            if n.id in top:
                declarations.setdefault(n.name, []).append(n)
        for stmt in self.tree.root_node.named_children:
            pairs = []
            if stmt.type == "export_statement" and stmt.child_by_field_name("source") is None:
                for clause in stmt.named_children:
                    if clause.type == "export_clause":
                        for spec in clause.named_children:
                            name = spec.child_by_field_name("name")
                            alias = spec.child_by_field_name("alias")
                            if (name and name.type == "identifier" and (not alias or alias.type == "identifier")
                                    and "type" not in self._keywords(stmt) | self._keywords(spec)):
                                pairs.append((self._text(name), self._text(alias or name)))
            elif stmt.type == "expression_statement" and stmt.named_children:
                assignment = stmt.named_children[0]
                if assignment.type != "assignment_expression":
                    continue
                left = assignment.child_by_field_name("left")
                right = assignment.child_by_field_name("right")
                if not left or not right or right.type != "identifier" or left.type != "member_expression":
                    continue
                obj, prop = left.child_by_field_name("object"), left.child_by_field_name("property")
                if obj and prop and obj.type == "identifier" and self._text(obj) not in declarations:
                    if self._text(obj) == "exports":
                        cjs.append((self._text(right), self._text(prop), False))
                        loader_refs.add(obj.start_byte)
                    elif self._text(obj) == "module" and self._text(prop) == "exports":
                        cjs.append((self._text(right), "default", True))
                        loader_refs.add(obj.start_byte)
            for local, exported in pairs:
                matches = declarations.get(local, ())
                if len(matches) == 1:
                    names = matches[0].attrs.extensions.setdefault("exportNames", [])
                    if exported not in names and len(names) < 32:
                        names.append(exported[:128])
        if not cjs or len(cjs) > 1 and any(default for _, _, default in cjs):
            return
        # An escape, conditional write, or computed mutation of the exports
        # object invalidates this deliberately small CommonJS pattern.
        stack = [self.tree.root_node]
        while stack:
            part = stack.pop()
            if (part.type in {"identifier", "shorthand_property_identifier"} and part.text in {b"exports", b"module"}
                    and part.start_byte not in loader_refs):
                return
            stack.extend(part.named_children)
        for local, exported, default in cjs:
            matches = declarations.get(local, ())
            if len(matches) == 1:
                ext = matches[0].attrs.extensions
                names = ext.setdefault("exportNames", [])
                if exported not in names and len(names) < 32:
                    names.append(exported[:128])
                if default:
                    ext["commonJSDefault"] = True

    def _signature(self, name: str, tokens: list[str]) -> str:
        return f"{name}({', '.join(tokens)})"

    # -- entity helpers ------------------------------------------------------
    def _function_entity(self, node, name: str, scope: _Scope, construct: str,
                         extra: dict, body_owner_kind: str = "function"):
        lexical = [*scope.lexical, name]
        tokens = self._param_tokens(node)
        extent = dict(extra)
        inner_name = node.child_by_field_name("name")
        if inner_name is not None and node.type in {"function_expression", "generator_function"}:
            extent["expressionName"] = self._text(inner_name)[:512]
        return_type = self._type_text(node.child_by_field_name("return_type"))
        if return_type:
            extent["returnAnnotation"] = return_type
        keywords = self._keywords(node)
        for kw in ("async", "generator", "static", "abstract", "declare"):
            if kw in keywords:
                extent[kw] = True
        if node.type == "generator_function_declaration" or "*" in keywords:
            extent["generator"] = True
        kind = "METHOD" if scope.kind in {"class", "interface", "object"} else "FUNCTION"
        created = self.builder.add(kind, name, ".".join(lexical), scope.owner_id, self._ref(node),
                                   construct, list(scope.lexical), lexical, self._identity_params(node),
                                   signature_text=self._signature(name, tokens), extensions=extent)
        self._param_entities(node, created, lexical)
        body = node.child_by_field_name("body")
        fn_scope = _Scope(body_owner_kind, created.id, lexical)
        if body is not None and body.type == "statement_block":
            for child in body.named_children:
                self._visit(child, fn_scope, {})
        elif body is not None:
            self._visit(body, fn_scope, {})
        return created

    def _param_child(self, child):
        """(name_node, kind, type_node) for one formal-parameter child."""
        name_node, kind, type_node = None, "pos", None
        if child.type == "identifier":
            name_node = child
        elif child.type in {"required_parameter", "optional_parameter"}:
            kind = "optional" if child.type == "optional_parameter" else "pos"
            pattern = child.child_by_field_name("pattern")
            type_node = child.child_by_field_name("type")
            if pattern is not None and pattern.type == "rest_pattern":
                kind = "vararg"
                named = pattern.named_children
                name_node = named[0] if named else None
            else:
                name_node = pattern
        elif child.type == "rest_pattern":
            kind = "vararg"
            named = child.named_children
            name_node = named[0] if named else None
        elif child.type == "assignment_pattern":
            name_node = child.child_by_field_name("left")
        return name_node, kind, type_node

    def _identity_params(self, node):
        params = node.child_by_field_name("parameters") or node.child_by_field_name("parameter")
        if params is None:
            return []
        tokens = []
        for param in [params] if params.type == "identifier" else params.named_children:
            if param.is_extra:
                continue
            name, kind, annotation = self._param_child(param)
            tokens.append(kind)
            for root in (name, annotation):
                stack = [root] if root is not None else []
                while stack:
                    part = stack.pop()
                    if part.is_extra:
                        continue
                    if part.children:
                        stack.extend(reversed(part.children))
                    else:
                        tokens.append(self._text(part))
            tokens.append(";")
        return tokens

    def _param_tokens(self, fn_node) -> list[str]:
        tokens = []
        params_node = fn_node.child_by_field_name("parameters") or fn_node.child_by_field_name("parameter")
        if params_node is None:
            return tokens
        if params_node.type == "identifier":  # Arrow with one unparenthesised parameter.
            return [self._text(params_node)]
        for child in params_node.named_children:
            name_node, kind, type_node = self._param_child(child)
            if name_node is None or name_node.type != "identifier":
                continue
            token = self._text(name_node)
            if kind == "optional":
                token += "?"
            tt = self._type_text(type_node)
            if tt:
                token = f"{token}:{tt}"
            if kind == "vararg":
                token = "*" + token
            tokens.append(token)
        return tokens

    def _param_entities(self, fn_node, owner, lexical: list[str]) -> None:
        params_node = fn_node.child_by_field_name("parameters") or fn_node.child_by_field_name("parameter")
        if params_node is None:
            return
        if params_node.type == "identifier":
            pname = self._text(params_node)
            self.builder.add("PARAMETER", pname, ".".join([*lexical, pname]), owner.id,
                             self._ref(params_node), "parameter", list(lexical), [*lexical, pname], [])
            return
        for child in params_node.named_children:
            name_node, kind, type_node = self._param_child(child)
            if name_node is None or name_node.type != "identifier":
                continue
            pname = self._text(name_node)
            extensions = {"parameterKind": kind}
            tt = self._type_text(type_node)
            if tt:
                extensions["annotation"] = tt
            self.builder.add("PARAMETER", pname, ".".join([*lexical, pname]), owner.id,
                             self._ref(name_node), "parameter", list(lexical), [*lexical, pname], [],
                             extensions=extensions)

    def _class_entity(self, node, name: str, scope: _Scope, construct: str, extra: dict):
        lexical = [*scope.lexical, name]
        extensions = dict(extra)
        heritage = node.child_by_field_name("heritage")
        if heritage is None:
            for child in node.named_children:
                if child.type == "class_heritage":
                    heritage = child
                    break
        if heritage is not None:
            extends, implements = [], []
            for child in heritage.named_children:
                if child.type == "implements_clause":
                    implements.extend(child.named_children)
                elif child.type == "extends_clause":
                    extends.extend(c for c in child.named_children if c.type != "type_arguments")
                else:
                    extends.append(child)
            if extends:
                extensions["superclass"] = spelling(extends[0])
                extensions["baseRanges"] = [self._ref(extends[0]).model_dump()]
            if implements:
                extensions["interfaces"] = [spelling(t) for t in implements[:8]]
                extensions["interfaceRanges"] = [self._ref(t).model_dump() for t in implements[:8]]
        for kw in ("abstract",):
            if kw in self._keywords(node):
                extensions[kw] = True
        created = self.builder.add("CLASS", name, ".".join(lexical), scope.owner_id, self._ref(node),
                                   construct, list(scope.lexical), lexical, [], extensions=extensions)
        body = node.child_by_field_name("body")
        if body is not None:
            self._visit(body, _Scope("class", created.id, lexical), {})
        return created

    # -- dispatch -------------------------------------------------------------
    def _visit(self, node, scope: _Scope, extra: dict) -> None:
        ntype = node.type
        if ntype == "export_statement":
            declaration = node.child_by_field_name("declaration")
            ext = dict(extra)
            ext["exported"] = True
            if "default" in self._keywords(node):
                ext["default"] = True
            if declaration is not None:
                self._visit(declaration, scope, ext)
            else:
                for child in node.named_children:
                    self._visit(child, scope, ext)
            return
        if ntype == "ambient_declaration":
            for child in node.named_children:
                self._visit(child, scope, {**extra, "declare": True})
            return
        if ntype in _FUNCTION_NODES or ntype == "function_signature":
            name_node = node.child_by_field_name("name")
            if name_node is None or self._damaged(node):
                return
            self._function_entity(node, self._text(name_node), scope, ntype, extra)
            return
        if ntype in {"arrow_function", "function_expression", "generator_function"}:
            name_node = node.child_by_field_name("name")
            if name_node is not None and not self._damaged(node):
                self._function_entity(node, self._text(name_node), scope, ntype, extra)
                return
            # Unrepresented scopes cannot donate their declarations to an outer owner.
            return
        if ntype in _CLASSES or ntype == "class":
            name_node = node.child_by_field_name("name")
            if name_node is not None and not self._damaged(node):
                self._class_entity(node, self._text(name_node), scope, ntype, extra)
                return
            return
        if ntype in {"lexical_declaration", "variable_declaration"}:
            if ntype == "variable_declaration":  # var is not block-scoped.
                with self.builder.block(scope.owner_id):
                    self._declarators(node, scope, extra)
            else:
                self._declarators(node, scope, extra)
            return
        if ntype == "method_definition":
            self._method(node, scope, extra)
            return
        if ntype == "method_signature":
            name_node = node.child_by_field_name("name")
            if name_node is not None and scope.kind in {"class", "interface"} and not self._damaged(node):
                self._function_entity(node, self._text(name_node), scope, ntype, extra)
            return
        if ntype in {"field_definition", "public_field_definition", "abstract_field_definition"}:
            self._field(node, scope, extra)
            return
        if ntype == "interface_declaration":
            name_node = node.child_by_field_name("name")
            if name_node is not None and not self._damaged(node):
                lexical = [*scope.lexical, self._text(name_node)]
                ext = dict(extra)
                for clause in node.named_children:
                    if clause.type == "extends_type_clause":
                        ext["baseInterfaces"] = [spelling(c) for c in clause.named_children[:8]]
                        ext["baseRanges"] = [self._ref(c).model_dump() for c in clause.named_children[:8]]
                created = self.builder.add("INTERFACE", self._text(name_node), ".".join(lexical),
                                           scope.owner_id, self._ref(node), ntype, list(scope.lexical),
                                           lexical, [], extensions=ext)
                body = node.child_by_field_name("body")
                if body is not None:
                    self._visit(body, _Scope("interface", created.id, lexical), {})
            return
        if ntype == "type_alias_declaration":
            name_node = node.child_by_field_name("name")
            if name_node is not None and not self._damaged(node):
                lexical = [*scope.lexical, self._text(name_node)]
                self.builder.add("TYPE", self._text(name_node), ".".join(lexical), scope.owner_id,
                                 self._ref(node), ntype, list(scope.lexical), lexical, [],
                                 extensions=dict(extra))
            return
        if ntype == "enum_declaration":
            self._enum(node, scope, extra)
            return
        if ntype == "property_signature":
            name_node = node.child_by_field_name("name")
            if name_node is not None and scope.kind == "interface" and not self._damaged(node):
                lexical = [*scope.lexical, self._text(name_node)]
                extensions = dict(extra)
                type_node = node.child_by_field_name("type")
                if type_node is not None:
                    tt = self._type_text(type_node)
                    if tt:
                        extensions["annotation"] = tt
                self.builder.add("FIELD", self._text(name_node), ".".join(lexical), scope.owner_id,
                                 self._ref(node), "property_signature", list(scope.lexical), lexical, [],
                                 extensions=extensions)
            return
        if ntype == "statement_block":
            block_scope = _Scope("block", scope.owner_id, scope.lexical)
            with self.builder.block(scope.owner_id, self._ref(node)):
                for child in node.named_children:
                    self._visit(child, block_scope, {})
            return
        if ntype == "object":
            # Reached only when not bound through a declarator: no reliable owner.
            return
        for child in node.children:
            self._visit(child, scope, {})

    def _declarators(self, node, scope: _Scope, extra: dict) -> None:
        for declarator in node.named_children:
            if declarator.type != "variable_declarator":
                self._visit(declarator, scope, {})
                continue
            name_node = declarator.child_by_field_name("name")
            value = declarator.child_by_field_name("value")
            lexical_owner = scope
            if name_node is None or name_node.type != "identifier" or self._damaged(declarator):
                if value is not None:
                    self._visit(value, scope, {})
                continue
            name = self._text(name_node)
            lexical = [*lexical_owner.lexical, name]
            ref = self._ref(declarator)
            if value is not None and value.type in {"arrow_function", "function_expression", "generator_function"}:
                self._function_entity(value, name, lexical_owner, value.type, extra)
                continue
            if value is not None and value.type in _CLASSES | {"class"}:
                self._class_entity(value, name, lexical_owner, value.type, extra)
                continue
            if value is not None and value.type == "object":
                created = self.builder.add("VARIABLE", name, ".".join(lexical), lexical_owner.owner_id,
                                           ref, "lexical_declaration", list(lexical_owner.lexical),
                                           lexical, [], extensions=dict(extra))
                self._object_members(value, created, lexical)
                continue
            self.builder.add("VARIABLE", name, ".".join(lexical), lexical_owner.owner_id, ref,
                             "lexical_declaration", list(lexical_owner.lexical), lexical, [],
                             extensions=dict(extra))
            if value is not None:
                self._visit(value, scope, {})

    def _object_members(self, obj_node, owner, lexical: list[str]) -> None:
        scope = _Scope("object", owner.id, lexical)
        for child in obj_node.named_children:
            if child.type == "method_definition":
                self._method(child, scope, {})
            elif child.type == "pair":
                key_node = child.child_by_field_name("key")
                value = child.child_by_field_name("value")
                if (key_node is None or key_node.type != "property_identifier"
                        or value is None or self._damaged(child)):
                    continue
                if value.type in {"arrow_function", "function_expression", "generator_function"}:
                    self._function_entity(value, self._text(key_node), scope, value.type, {})
                # Plain properties intentionally produce no standalone entity.

    def _method(self, node, scope: _Scope, extra: dict) -> None:
        if scope.kind not in {"class", "interface", "object"} or self._damaged(node):
            return
        name_node = node.child_by_field_name("name")
        if name_node is None or name_node.type not in {"property_identifier", "private_property_identifier"}:
            return
        name = self._text(name_node)
        extent = dict(extra)
        keywords = self._keywords(node)
        for kw in ("get", "set", "static", "async", "generator"):
            if kw in keywords:
                extent[kw] = True
        if name == "constructor":
            extent["constructor"] = True
        self._function_entity(node, name, scope, "method_definition", extent)

    def _field(self, node, scope: _Scope, extra: dict) -> None:
        if scope.kind not in {"class", "interface"}:
            return
        name_node = node.child_by_field_name("name") or node.child_by_field_name("property")
        value = node.child_by_field_name("value")
        if (name_node is None or name_node.type not in {"property_identifier", "private_property_identifier"}
                or self._damaged(node)):
            return
        name = self._text(name_node)
        if value is not None and value.type in {"arrow_function", "function_expression", "generator_function"}:
            self._function_entity(value, name, scope, value.type, {**extra, "classField": True})
            return
        lexical = [*scope.lexical, name]
        extensions = dict(extra)
        for kw in ("static", "readonly", "public", "private", "protected", "abstract"):
            if kw in self._keywords(node):
                extensions[kw] = True
        type_node = node.child_by_field_name("type")
        if type_node is not None:
            tt = self._type_text(type_node)
            if tt:
                extensions["annotation"] = tt
        self.builder.add("FIELD", name, ".".join(lexical), scope.owner_id, self._ref(node),
                         node.type, list(scope.lexical), lexical, [], extensions=extensions)
        if value is not None:
            self._visit(value, scope, {})

    def _enum(self, node, scope: _Scope, extra: dict) -> None:
        name_node = node.child_by_field_name("name")
        if name_node is None or self._damaged(node):
            return
        name = self._text(name_node)
        lexical = [*scope.lexical, name]
        created = self.builder.add("TYPE", name, ".".join(lexical), scope.owner_id, self._ref(node),
                                   "enum_declaration", list(scope.lexical), lexical, [],
                                   extensions=dict(extra))
        body = node.child_by_field_name("body")
        if body is not None:
            for child in body.named_children:
                if child.is_named and not self._damaged(child):
                    name_node = child.child_by_field_name("name") or child
                    if name_node.type not in {"property_identifier", "identifier"}:
                        continue
                    member = self._text(name_node)
                    self.builder.add("CONSTANT", member, ".".join([*lexical, member]), created.id,
                                     self._ref(child), "enum_member", list(lexical), [*lexical, member], [])


def extract_ecma(parsed: ParseResult, queries: QueryEngine):
    return _EcmaExtractor(parsed).run()
