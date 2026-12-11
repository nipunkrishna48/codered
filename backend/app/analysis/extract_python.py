"""Python definition extraction: stdlib AST primarily, Tree-sitter only for recovery."""

from __future__ import annotations

import ast

from .contracts import JsonValue
from .definitions import Builder, bounded_text, damaged_ranges, intersects
from .identity import file_id
from .parsers import ParseResult
from .query import RECOVERED_DEFINITIONS, QueryEngine
from .syntax import PythonSyntax

_CONDITIONAL_STATEMENTS = tuple(
    node for node in (ast.If, ast.Try, getattr(ast, "TryStar", None), ast.For, ast.AsyncFor,
                      ast.While, ast.Match) if node is not None
)

TESTED_CONSTRUCTS = [
    "module", "class_definition", "function_definition", "async_function_definition",
    "parameters", "annotated_assignment", "assignment", "instance_attribute",
]


def _unparse(node: ast.expr) -> str | None:
    if any(isinstance(part, ast.Constant) and isinstance(part.value, (str, bytes))
           for part in ast.walk(node)):
        return None
    try:
        return bounded_text(ast.unparse(node), 128)
    except Exception:
        return None


def _decorators(node) -> list[str]:
    out = []
    for dec in getattr(node, "decorator_list", []):
        target = dec.func if isinstance(dec, ast.Call) else dec
        text = _unparse(target) if isinstance(target, (ast.Name, ast.Attribute)) else None
        if text:
            out.append(text)
    return out[:8]


class _Scope:
    def __init__(self, kind: str, node_id: str, lexical: list[str]):
        self.kind = kind
        self.node_id = node_id
        self.lexical = lexical
        self.variables: set[str] = set()
        self.redirected: set[str] = set()
        self.receiver: str | None = None


class _PythonASTExtractor:
    def __init__(self, parsed: ParseResult, syntax: PythonSyntax):
        self.parsed = parsed
        self.syntax = syntax
        self.builder = Builder(parsed.source, "Python")
        module_name = self._module_name()
        self.module_name = module_name
        self.module_node = self.builder.add(
            "MODULE", module_name, module_name, file_id(parsed.source.path),
            parsed.source.span(0, len(parsed.source.data)), "module", [], [module_name], [],
            extensions={},
        )
        self.scopes: list[_Scope] = [_Scope("module", self.module_node.id, [module_name])]
        self.instance_attrs: dict[str, set[str]] = {}
        self.conditional = 0

    def _module_name(self) -> str:
        parts = self.parsed.source.path.split("/")
        stem = parts[-1].rsplit(".", 1)[0]
        if stem == "__init__":
            return parts[-2] if len(parts) > 1 else stem
        return stem

    def run(self) -> Builder:
        for stmt in self.syntax.tree.body:
            self._stmt(stmt)
        return self.builder

    # -- helpers ---------------------------------------------------------
    def _scope(self) -> _Scope:
        return self.scopes[-1]

    def _qualified(self, lexical: list[str]) -> str:
        return ".".join(lexical)

    def _params(self, node) -> tuple[list[str], list[tuple[str, str, object, bool]]]:
        """Return signature tokens and (name, kind, arg-node, is_method_self) rows."""
        tokens: list[str] = []
        rows: list[tuple[str, str, object, bool]] = []
        groups = (
            [(a, "posonly") for a in node.args.posonlyargs]
            + [(a, "pos") for a in node.args.args]
        )
        for arg, kind in groups:
            tokens.append(f"{kind}:{arg.arg}")
            rows.append((arg.arg, kind, arg, False))
        if node.args.vararg is not None:
            tokens.append(f"vararg:{node.args.vararg.arg}")
            rows.append((node.args.vararg.arg, "vararg", node.args.vararg, False))
        for arg in node.args.kwonlyargs:
            tokens.append(f"kwonly:{arg.arg}")
            rows.append((arg.arg, "kwonly", arg, False))
        if node.args.kwarg is not None:
            tokens.append(f"kwarg:{node.args.kwarg.arg}")
            rows.append((node.args.kwarg.arg, "kwarg", node.args.kwarg, False))
        return tokens, rows

    def _signature_text(self, name: str, rows) -> str:
        parts = []
        for pname, kind, _, _ in rows:
            marker = {"posonly": "", "pos": "", "vararg": "*", "kwonly": "", "kwarg": "**"}[kind]
            parts.append(marker + pname)
        return f"{name}({', '.join(parts)})"

    def _make_params(self, owner, lexical: list[str], rows) -> None:
        for pname, kind, arg, _ in rows:
            extensions: dict[str, JsonValue] = {"parameterKind": kind}
            annotation = _unparse(arg.annotation) if getattr(arg, "annotation", None) is not None else None
            if annotation:
                extensions["annotation"] = annotation
            self.builder.add(
                "PARAMETER", pname, self._qualified([*lexical, pname]), owner.id,
                self.syntax.span(arg), "parameter", lexical, [*lexical, pname], [],
                extensions=extensions,
            )

    def _bind_name(self, name: str, construct: str, ref, annotation: str | None = None) -> None:
        scope = self._scope()
        if name in scope.variables or name in scope.redirected:
            return
        scope.variables.add(name)
        kind = "FIELD" if scope.kind == "class" else "VARIABLE"
        extensions: dict[str, JsonValue] = {}
        if annotation:
            extensions["annotation"] = annotation
        self.builder.add(kind, name, self._qualified([*scope.lexical, name]), scope.node_id,
                         ref, construct, list(scope.lexical), [*scope.lexical, name], [],
                         extensions=extensions)

    def _bind_target(self, target, construct: str, annotation: str | None = None) -> None:
        if isinstance(target, ast.Name):
            self._bind_name(target.id, construct, self.syntax.span(target), annotation)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                self._bind_target(elt, construct)
        elif (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
              and target.value.id == self._scope().receiver):
            # Statically identifiable instance attribute, owned by the class.
            for scope in reversed(self.scopes):
                if scope.kind == "class":
                    seen = self.instance_attrs.setdefault(scope.node_id, set())
                    if target.attr not in seen:
                        seen.add(target.attr)
                        extensions: dict[str, JsonValue] = {}
                        if annotation:
                            extensions["annotation"] = annotation
                        self.builder.add(
                            "FIELD", target.attr, self._qualified([*scope.lexical, target.attr]),
                            scope.node_id, self.syntax.span(target), "instance_attribute",
                            list(scope.lexical), [*scope.lexical, target.attr], [],
                            extensions=extensions,
                        )
                    break

    def _recurse_children(self, node) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.stmt):
                self._stmt(child)
            elif isinstance(child, ast.ExceptHandler):
                for stmt in child.body:
                    self._stmt(stmt)
            elif type(child).__name__ == "match_case":
                for stmt in child.body:
                    self._stmt(stmt)
            else:
                self._recurse_children(child)

    # -- statements ------------------------------------------------------
    def _stmt(self, node) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._function(node)
        elif isinstance(node, ast.ClassDef):
            self._class(node)
        elif isinstance(node, ast.AnnAssign):
            self._bind_target(node.target, "annotated_assignment",
                              _unparse(node.annotation) if node.annotation is not None else None)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                self._bind_target(target, "assignment")
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            self._bind_target(node.target, "for_target")
            # A loop body can execute zero times, so definitions inside it are
            # retained but never treated as unconditionally established.
            self.conditional += 1
            try:
                for stmt in node.body + node.orelse:
                    self._stmt(stmt)
            finally:
                self.conditional -= 1
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    self._bind_target(item.optional_vars, "with_target")
            for stmt in node.body:
                self._stmt(stmt)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            self._scope().redirected.update(node.names)
        elif isinstance(node, ast.Import) or isinstance(node, ast.ImportFrom):
            return  # Import extraction is M4; do not fabricate variables here.
        elif isinstance(node, _CONDITIONAL_STATEMENTS):
            # Definitions inside any branch, handler, or loop body may never
            # execute; keep them declared but mark their binding uncertain.
            self.conditional += 1
            try:
                self._recurse_children(node)
            finally:
                self.conditional -= 1
        else:
            self._recurse_children(node)

    def _function(self, node) -> None:
        scope = self._scope()
        is_method = scope.kind == "class"
        kind = "METHOD" if is_method else "FUNCTION"
        construct = "async_function_definition" if isinstance(node, ast.AsyncFunctionDef) else "function_definition"
        lexical = [*scope.lexical, node.name]
        tokens, rows = self._params(node)
        extensions: dict[str, JsonValue] = {}
        decs = _decorators(node)
        if decs:
            extensions["decorators"] = decs
        if isinstance(node, ast.AsyncFunctionDef):
            extensions["async"] = True
        if is_method and node.name == "__init__":
            extensions["constructor"] = True
        ret = _unparse(node.returns) if node.returns is not None else None
        if ret:
            extensions["returnAnnotation"] = ret
        if self.conditional:
            extensions["conditionalDeclaration"] = True
        if (is_method and rows and rows[0][1] in {"pos", "posonly"}
                and not any(d.rsplit(".", 1)[-1] in {"staticmethod", "classmethod"} for d in decs)):
            extensions["instanceReceiver"] = rows[0][0]
        created = self.builder.add(
            kind, node.name, self._qualified(lexical), scope.node_id, self.syntax.span(node),
            construct, list(scope.lexical), lexical, tokens,
            signature_text=self._signature_text(node.name, rows), extensions=extensions,
        )
        self._make_params(created, lexical, rows)
        fn_scope = _Scope("function", created.id, lexical)
        fn_scope.variables.update(name for name, _, _, _ in rows)
        fn_scope.receiver = extensions.get("instanceReceiver")
        self.scopes.append(fn_scope)
        for stmt in node.body:
            self._stmt(stmt)
        self.scopes.pop()

    def _class(self, node) -> None:
        scope = self._scope()
        lexical = [*scope.lexical, node.name]
        extensions: dict[str, JsonValue] = {}
        decs = _decorators(node)
        if decs:
            extensions["decorators"] = decs
        bases = [_unparse(b) if isinstance(b, (ast.Name, ast.Attribute)) else "<expression>" for b in node.bases]
        if bases:
            extensions["bases"] = [text or "<expression>" for text in bases[:8]]
            extensions["baseRanges"] = [self.syntax.span(b).model_dump() for b in node.bases[:8]]
        if self.conditional:
            extensions["conditionalDeclaration"] = True
        created = self.builder.add(
            "CLASS", node.name, self._qualified(lexical), scope.node_id, self.syntax.span(node),
            "class_definition", list(scope.lexical), lexical, [], extensions=extensions,
        )
        self.scopes.append(_Scope("class", created.id, lexical))
        for stmt in node.body:
            self._stmt(stmt)
        self.scopes.pop()


def _extract_recovered(parsed: ParseResult, queries: QueryEngine) -> Builder:
    """Tree-sitter walk for AST-rejected Python; damaged subtrees are pruned entirely."""
    builder = Builder(parsed.source, "Python")
    parts = parsed.source.path.split("/")
    stem = parts[-1].rsplit(".", 1)[0]
    module_name = (parts[-2] if len(parts) > 1 else stem) if stem == "__init__" else stem
    root = builder.add("MODULE", module_name, module_name, file_id(parsed.source.path),
                       parsed.source.span(0, len(parsed.source.data)), "module", [], [module_name], [])
    damaged = damaged_ranges(parsed.recovery_regions)
    tree = parsed.payload
    result = queries.run(parsed, RECOVERED_DEFINITIONS)
    if result.diagnostics:
        raise ValueError("Recovery declaration query unavailable")
    candidates = {ref.startByte for group in result.matches for ref in group.captures["definition"]}

    def text(node) -> str:
        return parsed.source.data[node.start_byte:node.end_byte].decode("utf-8", "replace")

    def walk(node, owner_id: str, lexical: list[str], in_class: bool) -> None:
        ntype = node.type
        if ntype in {"function_definition", "class_definition"}:
            name_node = node.child_by_field_name("name")
            if (node.start_byte not in candidates or name_node is None
                    or intersects(node.start_byte, node.end_byte, damaged)):
                return
            name = text(name_node)
            child_lexical = [*lexical, name]
            if ntype == "class_definition":
                created = builder.add("CLASS", name, ".".join(child_lexical), owner_id,
                                      parsed.source.span(node.start_byte, node.end_byte),
                                      "class_definition", list(lexical), child_lexical, [])
                body = node.child_by_field_name("body")
                if body is not None:
                    for child in body.children:
                        walk(child, created.id, child_lexical, True)
                return
            kind = "METHOD" if in_class else "FUNCTION"
            created = builder.add(kind, name, ".".join(child_lexical), owner_id,
                                  parsed.source.span(node.start_byte, node.end_byte),
                                  "function_definition", list(lexical), child_lexical, [])
            params = node.child_by_field_name("parameters")
            if params is not None:
                for child in params.named_children:
                    if child.type == "identifier":
                        pname = text(child)
                        builder.add("PARAMETER", pname, ".".join([*child_lexical, pname]), created.id,
                                    parsed.source.span(child.start_byte, child.end_byte), "parameter",
                                    list(child_lexical), [*child_lexical, pname], [])
            body = node.child_by_field_name("body")
            if body is not None:
                for child in body.children:
                    walk(child, created.id, child_lexical, False)
            return
        for child in node.children:
            walk(child, owner_id, lexical, in_class)

    walk(tree.root_node, root.id, [module_name], False)
    return builder


def extract_python(parsed: ParseResult, queries: QueryEngine):
    if isinstance(parsed.payload, PythonSyntax):
        return _PythonASTExtractor(parsed, parsed.payload).run().extraction()
    return _extract_recovered(parsed, queries).extraction()
