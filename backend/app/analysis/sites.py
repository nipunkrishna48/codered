"""M4 source facts. The writer lives only as long as one original byte buffer."""

from .contracts import Annotation, Argument, CallSite, Expression, ImportSite, LiteralAttrs, LiteralFact
from .identity import fact_id, file_id


class SiteLimit(ValueError):
    pass


def literal(kind, value=None):
    # String contents (including route strings) and large numbers may carry
    # credentials. Consumers can request authorized source by reference.
    safe = (kind == "null" or type(value) is bool
            or (type(value) is int and -1000 <= value <= 1000))
    return LiteralAttrs(literalKind=kind, redacted=not safe, value=value if safe else None)


class Sites:
    def __init__(self, parsed, local):
        self.source = parsed.source
        self.language = parsed.record.language
        self.file = file_id(self.source.path)
        self.root = self.file
        self.declarations = local.nodes
        self.by_span = {}
        self.scopes = {self.file: []}
        parents = {e.targetId: e.sourceId for e in local.edges}
        for node in local.nodes:  # builders emit parents before children
            self.scopes[node.id] = [*self.scopes[parents[node.id]], node.name]
            if node.type == "MODULE":
                self.root = node.id
            else:
                self.by_span[node.source.startByte, node.source.endByte] = node
        self.facts = []

    def uncertain_bindings(self, names):
        """An unmodeled binder or explicit reassignment is negative evidence, never a target."""
        if not names:
            return
        for node in self.declarations:
            if node.name in names and node.type in {"FUNCTION", "METHOD", "CLASS", "TYPE", "INTERFACE"}:
                node.attrs.extensions["bindingUncertain"] = True
        for fact in self.facts:
            if fact.kind == "CALL_SITE" and fact.attrs.callee.split(".", 1)[0] in names:
                fact.attrs.extensions["bindingUncertain"] = True
            if fact.kind == "IMPORT_SITE" and fact.attrs.syntaxKind == "require" and "require" in names:
                fact.attrs.extensions["bindingUncertain"] = True

    def emit(self, model, kind, owner, source, attrs):
        if len(self.facts) >= 16384:
            raise SiteLimit
        self.facts.append(model(id=fact_id(owner, kind, source), kind=kind, ownerId=owner,
                                source=source, language=self.language, attrs=attrs))

    def argument(self, ref, name=None, value=None, identifier=None):
        return Argument(name=name[:512] if name else None, literal=value,
                        expression=Expression(source=ref, text=identifier))

    def call(self, owner, ref, callee, receiver, member, syntax, arguments, *, spread=False, **extensions):
        self.emit(CallSite, "CALL_SITE", owner, ref, {
            "callee": callee, "receiver": receiver, "member": member, "syntaxKind": syntax,
            "scope": self.scopes[owner], "arguments": arguments,
            "arity": None if spread else len(arguments), "extensions": extensions,
        })

    def imported(self, owner, ref, module, syntax, names, aliases, level=None, **extensions):
        self.emit(ImportSite, "IMPORT_SITE", owner, ref, {
            "module": module, "syntaxKind": syntax, "names": names,
            "aliases": aliases, "relativeLevel": level, "extensions": extensions,
        })

    def annotation(self, kind, owner, ref, name, receiver, member, arguments):
        self.emit(Annotation, kind, owner, ref, {
            "name": name, "receiver": receiver, "member": member, "arguments": arguments,
        })

    def literal_arguments(self):
        # A decorator and its application call can cite the same argument.
        seen = set()
        for fact in sorted(self.facts, key=lambda f: f.kind != "CALL_SITE"):
            for arg in getattr(fact.attrs, "arguments", ()):
                if arg.literal is None:
                    continue
                ref = arg.expression.source
                key = ref.startByte, ref.endByte
                if key not in seen:
                    self.emit(LiteralFact, "LITERAL", fact.ownerId, ref, arg.literal)
                    seen.add(key)
