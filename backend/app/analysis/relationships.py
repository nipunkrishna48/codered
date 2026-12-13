"""Static binding decisions and status-preserving M0 edge aggregation."""

from dataclasses import dataclass
from hashlib import sha256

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


def fact_digest(fact) -> str:
    """Digest a site fact including binding-relevant attributes, not just its ID.

    Pydantic field order is deterministic for a fixed contract version, so the
    wire serializer avoids a second Python-to-JSON conversion on large bundles.
    """
    return sha256(fact.model_dump_json().encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class EdgeDecision:
    """Trusted producer decision for one aggregated relationship."""

    id: str
    sourceId: str
    targetId: str
    type: str
    status: str
    siteIds: tuple[str, ...]
    supportingSiteIds: tuple[str, ...]
    candidateIds: tuple[str, ...]
    evidence: tuple[tuple[str, int, int, int | None, int | None], ...]


@dataclass(frozen=True)
class ProducerDecisions:
    """Immutable snapshot of binding decisions made before serialization.

    This is trusted in-process producer context, not a wire artifact. The
    standalone validator cannot reconstruct these choices from a bundle.
    """

    edges: tuple[EdgeDecision, ...]
    facts: tuple[tuple[str, str], ...]  # (fact id, canonical-payload digest)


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

    def snapshot(self, facts, artifact_edges=None) -> ProducerDecisions:
        """Copy decisions and referenced site payloads before later serialization.

        Fact IDs cover owner, kind and source coordinates only. The digest also
        covers binding-relevant attributes (callee, module, names and so on), so
        mutating a site without changing its canonical ID is still detected.
        With ``artifact_edges`` supplied, the snapshot covers every emitted edge,
        including containment created before resolution.
        """
        by_id = {fact.id: fact for fact in facts}
        decisions = []
        referenced = set()
        source = {edge.id: edge for edge in artifact_edges} if artifact_edges is not None else self.edges
        for ident, edge in source.items():
            site_ids = tuple(sorted(self.sites.get(ident, edge.attrs.siteIds)))
            support_ids = tuple(sorted(self.supports.get(
                ident, edge.attrs.extensions.get("supportingSiteIds", ()))))
            referenced.update(site_ids)
            referenced.update(support_ids)
            decisions.append(EdgeDecision(
                id=ident, sourceId=edge.sourceId, targetId=edge.targetId, type=edge.type,
                status=edge.status, siteIds=site_ids, supportingSiteIds=support_ids,
                candidateIds=tuple(sorted(self.candidates.get(ident, edge.attrs.candidateIds))),
                evidence=tuple((ref.file, ref.startLine, ref.endLine, ref.startByte, ref.endByte)
                               for ref in edge.evidence),
            ))
        digests = []
        for ident in sorted(referenced):
            fact = by_id.get(ident)
            if fact is None:
                raise ValueError("relationship references an unknown site fact")
            digests.append((ident, fact_digest(fact)))
        return ProducerDecisions(tuple(sorted(decisions, key=lambda item: item.id)), tuple(digests))
