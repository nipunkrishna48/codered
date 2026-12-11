"""M4 Tree-sitter captures, interpreted in their original syntax and declaration scope."""

import re

from .query import SITE_QUERIES
from .sites import literal


_CALLS = {"method_invocation", "object_creation_expression", "explicit_constructor_invocation",
          "call_expression", "new_expression"}
_OWNERS = {"FUNCTION", "METHOD", "CLASS", "INTERFACE"}
_UNREPRESENTED = {"lambda_expression", "arrow_function", "function_expression", "generator_function",
                  "method_definition", "class", "class_declaration"}
_IDENTIFIERS = {"identifier", "property_identifier", "private_property_identifier", "type_identifier",
                "this", "super", "import"}


def field(node, name):
    return node.child_by_field_name(name)


def children(node):
    return [c for c in node.named_children if not c.is_extra] if node is not None else []


def spelling(node):
    """Identifier/member chains only. Never serialize an arbitrary receiver expression."""
    if node is None:
        return "<expression>"
    if node.type in _IDENTIFIERS:
        return node.text.decode()[:512]
    if node.type in {"scoped_identifier", "scoped_type_identifier", "member_expression", "field_access"}:
        parts = children(node)
        if len(parts) >= 2:
            return (spelling(parts[0]) + "." + spelling(parts[-1]))[-512:]
    if node.type == "generic_type":
        return spelling(children(node)[0])
    return "<expression>"


def target(node):
    full = spelling(node)
    receiver, dot, member = full.rpartition(".")
    return full, receiver if dot else None, member if dot else None


def scalar(node):
    if node.type in {"string", "string_literal", "character_literal"}:
        return literal("string")
    if node.type in {"true", "false"}:
        return literal("boolean", node.type == "true")
    if node.type in {"null", "null_literal"}:
        return literal("null")
    if node.type == "number" or node.type.endswith(("_integer_literal", "_floating_point_literal")):
        text = node.text
        if len(text) <= 4 and text.isdigit():
            return literal("integer", int(text))
        return literal("number")
    return None


def java_argument_type(node):
    """Types of syntax literals, independent of whether their values may be published."""
    kind = node.type
    if kind == "string_literal":
        return "java.lang.String"
    if kind == "character_literal":
        return "char"
    if kind in {"true", "false"}:
        return "boolean"
    if kind.endswith("_integer_literal"):
        return "long" if node.text[-1:].lower() == b"l" else "int"
    if kind.endswith("_floating_point_literal"):
        return "float" if node.text[-1:].lower() == b"f" else "double"
    return None


def module_text(node):
    # Only copy plain module specifiers. No raw URLs, interpolation, escaped
    # strings, query strings or credentials. The exact spelling is in the span.
    raw = node.text[1:-1] if node else b""
    if re.fullmatch(rb"[@\w./#-]{1,512}", raw):
        return raw.decode()
    return ""


class TreeSites:
    def __init__(self, parsed, sites):
        self.parsed = parsed
        self.sites = sites

    def ref(self, node):
        return self.parsed.source.span(node.start_byte, node.end_byte)

    def declaration(self, node):
        return self.sites.by_span.get((node.start_byte, node.end_byte))

    def owner(self, node):
        while node is not None:
            if node.type == "program":
                break
            if node.type == "decorator":
                # Application expressions belong to the enclosing scope;
                # the separate DECORATOR fact belongs to the declaration.
                parent = node.parent
                if parent.type not in {"class_body", "export_statement"}:
                    node = parent.parent
                    continue
            defined = self.declaration(node)
            if defined and defined.type in _OWNERS:
                return defined.id
            if node.type in _UNREPRESENTED:
                return None
            if node.type == "class_body" and node.parent.type in {"object_creation_expression", "enum_constant"}:
                return None
            node = node.parent
        return self.sites.root

    def arguments(self, holder):
        args = []
        spread = False
        for arg in children(holder):
            name = None
            value = arg
            if arg.type == "element_value_pair":
                name = spelling(field(arg, "key"))
                value = field(arg, "value")
            spread |= arg.type == "spread_element"
            identifier = value.text.decode() if value.type == "identifier" and len(value.text) <= 256 else None
            args.append(self.sites.argument(self.ref(value), name, scalar(value), identifier))
        return args, spread

    def lexical_context(self, node):
        ranges = []
        for_scope = node.parent
        while for_scope is not None:
            defined = self.declaration(for_scope)
            if defined and defined.type in _OWNERS:
                break
            if for_scope.type in {"block", "statement_block"}:
                enclosing = self.declaration(for_scope.parent)
                if not enclosing or enclosing.type not in _OWNERS:
                    ranges.append([for_scope.start_byte, for_scope.end_byte])
            for_scope = for_scope.parent
        return {"lexicalBlockRanges": ranges[::-1]} if ranges else {}

    def call(self, node, owner):
        holder = field(node, "arguments")
        if holder is not None and holder.type == "template_string":
            return  # Tagged templates have different invocation semantics.
        args, spread = self.arguments(holder)
        if node.type == "method_invocation":
            obj = field(node, "object")
            member = spelling(field(node, "name"))
            receiver = spelling(obj) if obj else None
            name = (receiver + "." + member)[-512:] if receiver else member
            kind = "member" if receiver else "direct"
            member = member if receiver else None
        elif node.type in {"new_expression", "object_creation_expression", "explicit_constructor_invocation"}:
            name, receiver, member = target(field(node, "constructor") or field(node, "type"))
            kind = "constructor"
        else:
            func = field(node, "function")
            name, receiver, member = target(func)
            kind = "member" if member else "expression" if name == "<expression>" else "direct"
            values = children(holder)
            if name in {"require", "import"} and len(values) == 1 and values[0].type == "string":
                spec = module_text(values[0])
                aliases = {}
                parent = node.parent
                if parent.type == "variable_declarator" and name == "require":
                    binding = field(parent, "name")
                    if binding.type == "identifier":
                        aliases[spelling(binding)] = "*"
                    elif binding.type == "object_pattern":
                        for part in children(binding):
                            if part.type == "shorthand_property_identifier_pattern":
                                key = part.text.decode()[:512]
                                aliases[key] = key
                            elif part.type == "pair_pattern" and field(part, "value").type == "identifier":
                                aliases[spelling(field(part, "value"))] = spelling(field(part, "key"))
                self.sites.imported(owner, self.ref(node), spec, name, list(aliases.values()), aliases,
                                    moduleOmitted=not bool(spec), **self.lexical_context(node))
        context = self.lexical_context(node)
        if self.parsed.record.language == "Java":
            context["argumentTypes"] = [java_argument_type(n) for n in children(holder)]
        self.sites.call(owner, self.ref(node), name, receiver, member, kind, args, spread=spread, **context)

    def imported(self, node, owner):
        if node.type == "import_declaration":
            name = next(c for c in children(node) if c.type in {"scoped_identifier", "identifier"})
            module = spelling(name)
            wildcard = any(c.type == "asterisk" for c in children(node))
            names = ["*" if wildcard else module.rsplit(".", 1)[-1]]
            self.sites.imported(owner, self.ref(node), module, "java_import", names, {},
                                static=any(c.type == "static" for c in node.children), wildcard=wildcard)
            return
        require = next((c for c in children(node) if c.type == "import_require_clause"), None)
        if require is not None:
            module = module_text(field(require, "source"))
            self.sites.imported(owner, self.ref(node), module, "import_equals", ["*"],
                                {spelling(children(require)[0]): "*"}, moduleOmitted=not bool(module))
            return
        names, aliases, type_only = [], {}, []
        clause = next((c for c in children(node) if c.type in {"import_clause", "export_clause",
                                                                "namespace_export"}), None)
        for part in children(clause):
            if part.type == "identifier":
                original = "*" if node.type == "export_statement" else "default"
                names.append(original)
                aliases[spelling(part)] = original
            elif part.type == "namespace_import":
                names.append("*")
                aliases[spelling(children(part)[-1])] = "*"
            else:
                specs = [part] if part.type == "export_specifier" else children(part)
                for spec in specs:
                    if spec.type not in {"import_specifier", "export_specifier"}:
                        continue
                    original = spelling(field(spec, "name"))
                    names.append(original)
                    alias = field(spec, "alias")
                    if alias is not None:
                        aliases[spelling(alias)] = original
                    if any(c.type == "type" for c in spec.children):
                        type_only.append(original)
        reexport = node.type == "export_statement"
        if reexport and clause is None:
            names.append("*")
        module = module_text(field(node, "source"))
        self.sites.imported(owner, self.ref(node), module, "reexport" if reexport else "esm",
                            names, aliases, moduleOmitted=not bool(module),
                            typeOnly=any(c.type == "type" for c in node.children), typeOnlyNames=type_only)

    def annotation_owners(self, node):
        parent = node.parent
        if parent.type == "modifiers":
            parent = parent.parent
        if parent.type in {"class_body", "export_statement"}:
            # Some grammars place decorators before a method as siblings.
            following = node.next_named_sibling
            while following and (following.is_extra or following.type == "decorator"):
                following = following.next_named_sibling
            parent = following
        if parent is None:
            return []
        declaration = self.declaration(parent)
        if declaration:
            return [declaration.id]
        if parent.type == "field_declaration":
            return [defined.id for c in children(parent) if (defined := self.declaration(c))]
        if parent.type in {"required_parameter", "optional_parameter"}:
            pattern = field(parent, "pattern")
            parameter = self.declaration(pattern) if pattern else None
            return [parameter.id] if parameter else []
        if parent.type in {"public_field_definition", "field_definition"}:
            value = field(parent, "value")
            bound = self.declaration(value) if value else None
            return [bound.id] if bound else []
        return []

    def annotation(self, node):
        if node.type == "decorator":
            expr = children(node)[0]
            name_node = field(expr, "function") if expr.type == "call_expression" else expr
            args, _ = self.arguments(field(expr, "arguments"))
            kind = "DECORATOR"
        else:
            name_node = field(node, "name")
            args, _ = self.arguments(field(node, "arguments"))
            kind = "ANNOTATION"
        for owner in self.annotation_owners(node):
            self.sites.annotation(kind, owner, self.ref(node), *target(name_node), args)

    def extract(self, queries):
        result = queries.run(self.parsed, SITE_QUERIES[self.parsed.parser.variant])
        if result.diagnostics:
            return result.diagnostics
        root = self.parsed.payload.root_node
        for match in result.matches:
            for capture, (span,) in match.captures.items():
                node = root.named_descendant_for_byte_range(span.startByte, span.endByte)
                if capture in {"decorator", "annotation"}:
                    self.annotation(node)
                    continue
                owner = self.owner(node)
                if owner is None:
                    continue
                if capture == "import":
                    self.imported(node, owner)
                elif node.type in _CALLS:
                    self.call(node, owner)
        # Declarations deliberately omitted in M3 (e.g. a destructured formal)
        # must still prevent a same-name outer function from being chosen.
        names = set()
        require_ranges = {(f.source.startByte, f.source.endByte) for f in self.sites.facts
                          if f.kind == "IMPORT_SITE" and f.attrs.syntaxKind == "require"}
        pending = [root]
        while pending:
            part = pending.pop()
            pending.extend(part.named_children)
            pattern = None
            if part.type in {"assignment_expression", "augmented_assignment_expression"}:
                left = field(part, "left")
                if left and left.type == "identifier":
                    names.add(spelling(left))
            elif part.type in {"object_pattern", "array_pattern"}:
                value = field(part.parent, "value")
                if (part.parent.type == "variable_declarator" and value is not None
                        and (value.start_byte, value.end_byte) in require_ranges):
                    continue  # Named imports from this exact initializer have their own bindings.
                pattern = part
            elif part.type in {"catch_clause", "enhanced_for_statement", "catch_formal_parameter"}:
                pattern = field(part, "parameter") or field(part, "name")
            if pattern:
                stack = [pattern]
                while stack:
                    item = stack.pop()
                    if item.type in {"identifier", "shorthand_property_identifier_pattern"}:
                        names.add(item.text.decode())
                    stack.extend(item.named_children)
        self.sites.uncertain_bindings(names)
        return ()
