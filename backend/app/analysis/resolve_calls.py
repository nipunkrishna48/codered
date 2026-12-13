"""Lexical, imported and nominal-type lookups. All operations use normalized records."""

import re

from .relationships import Choice, candidates
from .contracts import SourceReference
from .resolve_imports import ECMA, TYPES


_PATH = re.compile(r"(?:[^\W\d]|[$_])[\w$]*(?:\.(?:[^\W\d]|[$_])[\w$]*)*$")
_COBOL_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_-]*$")
_PRIMITIVES = {"byte", "short", "int", "long", "float", "double", "boolean", "char"}


def in_block(node_or_site, ref):
    ranges = node_or_site.attrs.extensions.get("lexicalBlockRanges", ())
    return all(start <= ref.startByte < end for start, end in ranges)


class Calls:
    def __init__(self, index, imports, relationships):
        self.index = index
        self.imports = imports
        self.relationships = relationships
        self.bases = {}
        self.parameters = {}

    def params(self, method):
        if method.id not in self.parameters:
            self.parameters[method.id] = sorted(
                (n for n in self.index.children_of(method.id) if n.type == "PARAMETER"),
                key=lambda n: n.source.startByte)
        return self.parameters[method.id]

    def local(self, scope, name, ref, *, types):
        found = [n for n in self.imports.declarations(scope.id, name) if in_block(n, ref)]
        if types and scope.language == "Java":
            found = [n for n in found if n.type in TYPES]
        if not found:
            return []
        depth = max(len(n.attrs.extensions.get("lexicalBlockRanges", ())) for n in found)
        return [n for n in found if len(n.attrs.extensions.get("lexicalBlockRanges", ())) == depth]

    def lexical(self, owner, ref, name, *, types=False):
        root, *rest = name.split(".")
        scopes = [owner, *self.index.ancestors_of(owner.id)]
        for scope in scopes:
            if scope.type == "FILE" and scope.language == "Python":
                break  # Structural FILE -> MODULE does not introduce a variable in that module.
            if scope.type == "CLASS" and scope.id != owner.id and owner.language != "Java":
                continue  # Class bodies are not enclosing method variable scopes.
            local = self.local(scope, root, ref, types=types)
            star = self.imports.bound.get((scope.id, "*"), ())
            if scope.language == "Python" and star:
                return Choice(reason="Wildcard import prevents a unique lexical binding.")
            # An exact dotted import may bind only a prefix of a longer chain.
            for size in range(len(rest) + 1, -1, -1):
                key = ".".join([root, *rest[:size]])
                bound = [b for b in self.imports.bound.get((scope.id, key), ()) if in_block(b.site, ref)]
                if not bound:
                    continue
                if len(bound) != 1:
                    return Choice(tuple(sorted({i for b in bound for i in b.choice.ids})),
                                  reason="Multiple import bindings in the same scope.")
                b = bound[0]
                if b.site.attrs.extensions.get("conditional"):
                    return Choice(b.choice.ids, reason="Conditional import may not establish this binding.")
                if b.type_only and not types:
                    return Choice(reason="Type-only binding is not a runtime value.")
                if local and not (b.site.attrs.syntaxKind == "require" and len(local) == 1
                                  and local[0].source.startByte <= b.site.source.startByte
                                  and local[0].source.endByte >= b.site.source.endByte):
                    return Choice(reason="Import name is also declared or rebound in this scope.")
                if scope.id == owner.id and b.site.source.startByte >= ref.startByte and (
                        owner.language == "Python" or b.site.attrs.syntaxKind == "require"):
                    return Choice(reason="Import binding not yet established.")
                return self.descend(b.choice, rest[size:], types)
            if local:
                if scope.id == owner.id and owner.language != "Java":
                    later = [n for n in local if n.source.startByte >= ref.startByte
                             and n.attrs.constructType not in {"function_declaration", "generator_function_declaration"}]
                    if later:
                        return Choice(reason="Declaration is not established at this site.")
                if owner.language == "Java" and scope.type in TYPES and all(n.type == "METHOD" for n in local):
                    return self.descend(self.methods(scope, root), rest, types)
                return self.descend(candidates(local), rest, types)
        if owner.language == "Java":
            return self.java_fallback(owner, name)
        return Choice()

    def descend(self, choice, parts, types):
        for part in parts:
            support = choice.support
            if not choice.unique:
                ids = set()
                supports = set(support)
                for key in choice.ids:
                    candidate = self.descend(Choice((key,), "resolved"), [part], types)
                    ids.update(candidate.ids)
                    supports.update(candidate.support)
                choice = Choice(tuple(sorted(ids)), reason=choice.reason, support=tuple(sorted(supports)))
                continue
            node = self.index.get(choice.unique)
            if node is None:
                return Choice()
            if node.type == "FILE" and node.language in ECMA:
                found = self.imports.exported(choice, part, types=types)
            elif node.type == "MODULE" and node.language == "Python":
                found = self.imports.python_exported(Choice((node.id,), "resolved"), part)
            elif node.type in TYPES | {"MODULE"}:
                found = candidates(self.imports.declarations(node.id, part))
            else:
                return Choice()
            support = (*support, *found.support)
            choice = Choice(found.ids, found.status, found.reason, support)
        return choice

    def java_fallback(self, owner, name):
        exact = self.imports.java_types(name) if "." in name else []
        if exact:
            return candidates(n for n in exact if self.imports.accessible(n, owner))
        file = self.imports.files[owner.source.file]
        packages = [n for n in self.index.children_of(file.id) if n.type == "PACKAGE"]
        qualified = f"{packages[0].name}.{name}" if len(packages) == 1 else name
        own = self.imports.java_types(qualified)
        if own:
            return candidates(own)
        wild = self.imports.bound.get((file.id, "*"), ())
        found = []
        for binding in wild:
            a = binding.site.attrs
            if a.extensions.get("static"):
                for cls in self.imports.java_types(a.module):
                    found.extend(n for n in self.imports.declarations(cls.id, name)
                                 if "static" in n.attrs.extensions.get("modifiers", ()))
            else:
                found.extend(self.imports.java_types(f"{a.module}.{name}"))
        if len(wild) > 1:
            return Choice(tuple(sorted({n.id for n in found})), reason="Multiple on-demand namespaces.")
        return candidates(n for n in found if self.imports.accessible(n, owner))

    def inheritance(self, cls):
        ext = cls.attrs.extensions
        bases = list(ext.get("bases", ())) + list(ext.get("baseInterfaces", ()))
        if ext.get("superclass"):
            bases.append(ext["superclass"])
        parent = self.index.parent_of(cls.id)
        for kind, names in (("EXTENDS", bases), ("IMPLEMENTS", ext.get("interfaces", ()))):
            refs = ext.get("baseRanges" if kind == "EXTENDS" else "interfaceRanges", ())
            for i, name in enumerate(names):
                if not name:
                    continue
                type_context = cls.language == "Java" or kind == "IMPLEMENTS" or cls.type == "INTERFACE"
                choice = self.lexical(parent, cls.source, name, types=type_context) if _PATH.fullmatch(name) else Choice()
                base = self.index.get(choice.unique)
                if base and (base.type not in TYPES or base.id == cls.id or (
                        cls.type == "CLASS" and kind == "EXTENDS" and base.type != "CLASS") or (
                        cls.language == "Java" and (base.type == "INTERFACE") !=
                        (kind == "IMPLEMENTS" or cls.type == "INTERFACE"))):
                    choice = Choice(reason="Declaration is not an applicable base type.")
                ref = SourceReference.model_validate(refs[i]) if i < len(refs) else cls.source
                self.relationships.add(cls, kind, name if _PATH.fullmatch(name) else "<expression>", choice, ref,
                                       support=choice.support)
                if kind == "EXTENDS":
                    self.bases.setdefault(cls.id, []).append(choice)

    def methods(self, cls, name, seen=()):
        if cls.id in seen or len(seen) >= 16:
            return Choice(reason="Incomplete inheritance chain.")
        local = self.imports.declarations(cls.id, name)
        if local and cls.language != "Java":
            return candidates(local)
        bases = self.bases.get(cls.id, ())
        if len(bases) == 1 and bases[0].unique:
            inherited = self.methods(self.index.get(bases[0].unique), name, (*seen, cls.id))
            if not local:
                return inherited
            local.extend(self.index.get(key) for key in inherited.ids)
        return candidates(local)

    def parameter_type(self, spelling, scope):
        if spelling in _PRIMITIVES or spelling == "java.lang.String":
            return spelling
        if not spelling or not _PATH.fullmatch(spelling):
            return None
        binding = self.lexical(scope, scope.source, spelling, types=True)
        if binding.unique:
            return binding.unique
        if spelling == "String" and not binding.ids:
            file = self.imports.files[scope.source.file]
            if not any((file.id, key) in self.imports.bound for key in ("String", "*")):
                return "java.lang.String"
        return None

    def java_overload(self, site, methods):
        if not methods:
            return Choice()
        actual = list(site.attrs.extensions.get("argumentTypes", [None] * len(site.attrs.arguments)))
        for i, arg in enumerate(site.attrs.arguments):
            if i < len(actual) and actual[i] is None and arg.expression.text:
                variable = self.lexical(self.index.get(site.ownerId), site.source, arg.expression.text)
                decl = self.index.get(variable.unique)
                if decl and decl.type in {"PARAMETER", "FIELD", "VARIABLE"}:
                    actual[i] = self.parameter_type(decl.attrs.extensions.get("annotation"), decl)
        viable, exact = [], []
        for method in methods:
            formal = [n.attrs.extensions.get("annotation") for n in self.params(method)]
            varargs = bool(formal and (formal[-1] or "").endswith("..."))
            if len(formal) != len(actual) and not (varargs and len(actual) >= len(formal) - 1):
                continue
            viable.append(method)
            if all(actual) and not varargs and len(actual) == len(formal):
                if all(a == self.parameter_type(f, method) for a, f in zip(actual, formal)):
                    exact.append(method)
        if exact:
            return candidates(exact)
        if len(methods) == len(viable) == 1 and not all(actual) and len(formal) == len(actual) and all(
                a is None or a == f for a, f in zip(actual, formal)):
            # A named, unique member in a proven declaring type. Unknown
            # arguments do not disambiguate overloaded methods.
            return candidates(viable)
        return Choice(tuple(sorted(n.id for n in viable)), reason="No unique exact parameter-type match.")

    def callable(self, site, choice, *, instance=False, through_type=False, super_dispatch=False):
        nodes = [self.index.get(i) for i in choice.ids]
        if not nodes or any(n is None for n in nodes):
            return Choice(reason=choice.reason or "No source declaration.")
        if any(n.attrs.extensions.get("bindingUncertain") for n in nodes):
            return Choice(choice.ids, reason="Declaration may be rebound or shadowed.")
        if any(n.attrs.extensions.get("conditionalDeclaration") for n in nodes):
            if choice.unique:
                return Choice(choice.ids, "inferred", "Declaration is only conditionally established.")
            return Choice(choice.ids, reason="Conditionally established declaration is not unique.")
        if len(nodes) == 1 and not choice.unique:
            return choice
        owner = self.index.get(site.ownerId)
        if site.language == "Java":
            nodes = [n for n in nodes if self.imports.accessible(n, owner)]
            if not nodes:
                return Choice(reason="No provably accessible declaration.")
        if len(nodes) == 1 and nodes[0].type == "CLASS":
            cls = nodes[0]
            if site.language == "Java" and site.attrs.syntaxKind == "constructor":
                declared = [n for n in self.index.children_of(cls.id) if n.attrs.extensions.get("constructor")]
                if declared:
                    return self.java_overload(site, [n for n in declared if self.imports.accessible(n, owner)])
                return choice if site.attrs.arity == 0 and cls.attrs.constructType == "class_declaration" else Choice()
            if site.language == "Python" or site.attrs.syntaxKind == "constructor":
                return choice  # Class construction, not a fabricated initializer.
            return Choice()
        if any(n.type not in {"FUNCTION", "METHOD"} for n in nodes):
            return Choice(choice.ids if not choice.unique else (), reason="Binding is not a unique callable.")
        if site.language == "Java":
            if len({self.index.parent_of(n.id).id for n in nodes}) != 1:
                return choice if not choice.unique else Choice()
            choice = self.java_overload(site, nodes)
        method = self.index.get(choice.unique)
        if not method:
            return choice
        ext = method.attrs.extensions
        mods = ext.get("modifiers", ())
        static = ext.get("static") or "static" in mods or any(
            d in {"staticmethod", "classmethod"} for d in ext.get("decorators", ()))
        if method.type == "METHOD" and through_type and not static:
            return Choice(reason="Instance method requires a statically recognized receiver.")
        if super_dispatch:
            return choice if "abstract" not in mods else Choice()
        if (instance or (site.language == "Java" and method.type == "METHOD")) and not static:
            if not ({"final", "private"} & set(mods)):
                return Choice(choice.ids, "inferred", "Declared member; runtime receiver may override it.")
        if ext.get("decorators") and not static:
            return Choice(choice.ids, "inferred", "Decorated callable may be replaced at runtime.")
        return choice

    def call(self, site):
        a = site.attrs
        owner = self.index.get(site.ownerId)
        if a.extensions.get("bindingUncertain"):
            return Choice(reason="Name may be rebound or shadowed by unmodeled syntax.")
        if not _PATH.fullmatch(a.callee) and not (
                site.language == "COBOL" and _COBOL_WORD.fullmatch(a.callee)):
            return Choice(reason="Computed or dynamic callee.")
        if site.language == "COBOL":
            # PERFORM resolves lexically within the program; CALL of a whole
            # program resolves to that program's MODULE declaration, and a
            # paragraph PERFORMed from another program resolves when the
            # declaration name is unique across COBOL files.
            choice = self.lexical(owner, site.source, a.callee)
            if choice.ids:
                return self.callable(site, choice)
            decls = [n for n in self.index.find(name=a.callee)
                     if n.language == "COBOL" and n.type in {"FUNCTION", "MODULE"}]
            funcs = [n for n in decls if n.type == "FUNCTION"]
            if funcs:
                return self.callable(site, candidates(funcs))
            if decls:
                return candidates(decls)
            return Choice(reason="No COBOL declaration with that name.")
        classes = [n for n in [owner, *self.index.ancestors_of(owner.id)] if n.type == "CLASS"]
        cls = classes[0] if classes else None
        if site.language == "Java" and a.syntaxKind == "constructor":
            if a.callee == "this" and cls:
                target = candidates([cls])
            elif a.callee == "super" and cls:
                bases = self.bases.get(cls.id, ())
                target = bases[0] if len(bases) == 1 else Choice()
            else:
                target = self.lexical(owner, site.source, a.callee, types=True)
            return self.callable(site, target)
        if not a.receiver:
            choice = self.lexical(owner, site.source, a.callee)
            if not choice.ids and site.language == "Java" and cls and not choice.reason.startswith("Import"):
                choice = self.methods(cls, a.callee)
            in_static = site.language == "Java" and "static" in owner.attrs.extensions.get("modifiers", ())
            return self.callable(site, choice, through_type=in_static)
        receiver = self.lexical(owner, site.source, a.receiver)
        obj = self.index.get(receiver.unique)
        if site.language == "Java" and a.receiver in {"this", "super"} and (
                "static" in owner.attrs.extensions.get("modifiers", ())):
            return Choice()
        if cls and a.receiver == "super" and site.language == "Java":
            bases = self.bases.get(cls.id, ())
            if len(bases) == 1 and bases[0].unique:
                return self.callable(site, self.methods(self.index.get(bases[0].unique), a.member), super_dispatch=True)
            return Choice()
        if cls and (a.receiver == "this" and site.language != "Python" and owner.type == "METHOD"
                    and self.index.parent_of(owner.id) == cls or
                    owner.type == "METHOD" and a.receiver == owner.attrs.extensions.get("instanceReceiver")):
            static_receiver = bool(owner.attrs.extensions.get("static"))
            return self.callable(site, self.methods(cls, a.member), instance=not static_receiver, through_type=static_receiver)
        if obj and obj.type in {"PARAMETER", "VARIABLE", "FIELD"}:
            annotation = obj.attrs.extensions.get("annotation", "")
            if _PATH.fullmatch(annotation):
                typed = self.lexical(self.index.parent_of(obj.id), obj.source, annotation, types=True)
                decl = self.index.get(typed.unique)
                if decl and decl.type in TYPES:
                    return self.callable(site, self.methods(decl, a.member), instance=True)
            return Choice(reason="Receiver has no supported declared type.")
        if obj and obj.type in TYPES:
            return self.callable(site, self.methods(obj, a.member), through_type=True)
        if receiver.ids and not receiver.unique:
            return self.descend(receiver, [a.member], False)
        choice = self.lexical(owner, site.source, a.callee)
        return self.callable(site, choice)
