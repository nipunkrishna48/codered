"""Read M4 sites from the existing AST. Never unparse an arbitrary expression."""

import ast

from .sites import literal


def _target(node):
    if isinstance(node, ast.Name):
        return node.id[:512], None, None
    if isinstance(node, ast.Attribute):
        base = _target(node.value)[0]
        member = node.attr[:512]
        return f"{base}.{member}"[-512:], base, member
    return "<expression>", None, None


class PythonSites(ast.NodeVisitor):
    def __init__(self, syntax, sites):
        self.span = syntax.span
        self.sites = sites
        self.owner = sites.root
        self.conditional = 0

    def visit_Module(self, node):
        self.generic_visit(node)
        names = set()
        params = {n.name for n in self.sites.declarations if n.type == "PARAMETER"}
        for part in ast.walk(node):
            if isinstance(part, (ast.Nonlocal, ast.Global)):
                names.update(part.names)
            elif isinstance(part, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and part.name:
                names.add(part.name)
            elif isinstance(part, ast.MatchMapping) and part.rest:
                names.add(part.rest)
            elif isinstance(part, (ast.comprehension, ast.NamedExpr, ast.AugAssign)):
                names.update(n.id for n in ast.walk(part.target) if isinstance(n, ast.Name))
            elif isinstance(part, ast.Name) and isinstance(part.ctx, ast.Del):
                names.add(part.id)
            elif isinstance(part, ast.Name) and isinstance(part.ctx, ast.Store) and part.id in params:
                names.add(part.id)
        self.sites.uncertain_bindings(names)

    def conditional_body(self, node):
        self.conditional += 1
        self.generic_visit(node)
        self.conditional -= 1

    visit_If = visit_Try = visit_TryStar = visit_For = visit_AsyncFor = visit_While = visit_Match = conditional_body

    def arguments(self, call):
        rows = [(a, a, None) for a in call.args]
        rows.extend((kw, kw if kw.arg is None else kw.value, kw.arg) for kw in call.keywords)
        args = []
        for _, value, name in sorted(rows, key=lambda row: (row[0].lineno, row[0].col_offset)):
            data = None
            if isinstance(value, ast.Constant):
                kind = {str: "string", bool: "boolean", int: "integer", float: "number",
                        bytes: "bytes", type(None): "null"}.get(type(value.value), "other")
                data = literal(kind, value.value)
            ref = self.span(value)
            # AST normalizes some Unicode identifiers; expression text, if
            # supplied, must refer to original bytes.
            args.append(self.sites.argument(ref, name, data))
        return args

    def visit_Call(self, node):
        name, receiver, member = _target(node.func)
        spread = any(isinstance(a, ast.Starred) for a in node.args) or any(k.arg is None for k in node.keywords)
        kind = "member" if member else "direct" if isinstance(node.func, ast.Name) else "expression"
        self.sites.call(self.owner, self.span(node), name, receiver, member,
                        kind, self.arguments(node), spread=spread)
        self.generic_visit(node)

    def visit_Import(self, node):
        for entry in node.names:
            aliases = {entry.asname: entry.name} if entry.asname else {}
            self.sites.imported(self.owner, self.span(entry), entry.name, "import", [entry.name], aliases,
                                conditional=bool(self.conditional))

    def visit_ImportFrom(self, node):
        aliases = {}
        ambiguous = set()
        for a in node.names:
            if a.asname:
                if a.asname in aliases and aliases[a.asname] != a.name:
                    ambiguous.add(a.asname)
                aliases[a.asname] = a.name
        if ambiguous:
            # The contract map cannot represent two bindings for one local
            # spelling. Preserve separate source-backed occurrences instead.
            for a in node.names:
                self.sites.imported(self.owner, self.span(a), node.module or "", "from", [a.name],
                                    {a.asname: a.name} if a.asname else {}, node.level, conditional=bool(self.conditional))
            return
        self.sites.imported(self.owner, self.span(node), node.module or "", "from",
                            [a.name for a in node.names], aliases, node.level, conditional=bool(self.conditional))

    def declaration(self, node):
        ref = self.span(node)
        definition = self.sites.by_span.get((ref.startByte, ref.endByte))
        if definition is None:
            return
        for dec in node.decorator_list:
            target = dec.func if isinstance(dec, ast.Call) else dec
            self.sites.annotation("DECORATOR", definition.id, self.span(dec), *_target(target),
                                  self.arguments(dec) if isinstance(dec, ast.Call) else [])
        # Bases, defaults, annotations and decorator expressions are in the
        # enclosing lexical context. Only the declaration body changes owner.
        for key, value in ast.iter_fields(node):
            if key == "body":
                continue
            for child in value if isinstance(value, list) else [value]:
                if isinstance(child, ast.AST):
                    self.visit(child)
        previous = self.owner
        self.owner = definition.id
        for stmt in node.body:
            self.visit(stmt)
        self.owner = previous

    visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = declaration

    def visit_Lambda(self, node):
        self.visit(node.args)  # Body has no representable owner.
