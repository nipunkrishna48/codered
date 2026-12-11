"""Static binding decisions and status-preserving M0 edge aggregation."""

from dataclasses import dataclass

from .contracts import Edge, Node
from .identity import edge_id, entity_id


@dataclass(frozen=True)
class Choice:
    ids: tuple[str, ...] = ()
    status: str = "unresolved"
    reason: str = "No supported static binding."
    # Exact import/call sites that justify an indirect (re-export) binding.
    support: tuple[str, ...] = ()

    @property
    def unique(self):
        return self.ids[0] if len(self.ids) == 1 and self.status != "unresolved" else None


def candidates(nodes, reason="Ambiguous declarations in the applicable scope."):
    ids = tuple(sorted({n.id for n in nodes}))
    if len(ids) == 1:
        return Choice(ids, "resolved", "")
    return Choice(ids, reason=reason if ids else "No supported static binding.")


class Relationships:
    def __init__(self):
        self.placeholders = {}
        self.edges = {}
        self.refs = {}
        self.sites = {}
        self.candidates = {}
        self.supports = {}
        self.fact_refs = {}

    def placeholder(self, owner, spelling, role, known=False):
        kind = "knownExternal" if known else "unknown"
        spelling = spelling or "<module>"
        ident = entity_id(owner.language, owner.source.file, [owner.id, kind], "EXTERNAL_SYMBOL",
                          [role, spelling], [])
        if ident not in self.placeholders:
            self.placeholders[ident] = Node(id=ident, type="EXTERNAL_SYMBOL", language=owner.language,
                                           name=spelling[:512], qualifiedName=spelling[:512], source=None,
                                           attrs={"placeholderKind": kind})
        return self.placeholders[ident]

    def add(self, owner, kind, spelling, choice, ref, site=None, support=()):
        target = choice.unique
        if target is None:
            target = self.placeholder(owner, spelling, kind).id
        ident = edge_id(owner.id, target, kind, choice.status)
        if ident not in self.edges:
            dependency = "internal"
            if target in self.placeholders:
                dependency = "external" if choice.unique else "unknown"
            self.edges[ident] = Edge(id=ident, sourceId=owner.id, targetId=target, type=kind,
                                     status=choice.status, evidence=[], attrs={
                                         "dependencyKind": dependency,
                                         "resolutionReason": choice.reason or None})
            self.refs[ident] = {}
            self.sites[ident] = set()
            self.candidates[ident] = set()
            self.supports[ident] = set()
        self.refs[ident][(ref.file, ref.startByte, ref.endByte)] = ref
        if site:
            self.sites[ident].add(site.id)
        for site_id in support:
            self.supports[ident].add(site_id)
            ref = self.fact_refs.get(site_id)
            if ref is not None:
                self.refs[ident][(ref.file, ref.startByte, ref.endByte)] = ref
        if choice.status != "resolved":
            self.candidates[ident].update(choice.ids)

    def finish(self):
        for ident, edge in self.edges.items():
            edge.evidence = [v for _, v in sorted(self.refs[ident].items())]
            edge.attrs.siteIds = sorted(self.sites[ident])
            edge.attrs.candidateIds = sorted(self.candidates[ident])
            if self.supports[ident]:
                edge.attrs.extensions["supportingSiteIds"] = sorted(self.supports[ident])
        return list(self.placeholders.values()), list(self.edges.values())
