"""Repository-wide multimap index over normalized nodes (no resolution)."""

from collections import Counter, defaultdict

from .contracts import Edge, Node


class SymbolIndex:
    """Lookup by id, name, qualified name, file, owner, scope, language, module/package, signature.

    Every multi-result lookup returns candidates sorted by node id. Ambiguity is
    preserved: callers receive all candidates and must not pick the first.
    """

    def __init__(self, nodes: list[Node], edges: list[Edge]):
        self._by_id = {n.id: n for n in nodes}
        self._parent: dict[str, str] = {}
        self._children: dict[str, list[str]] = defaultdict(list)
        for edge in edges:
            if edge.type != "CONTAINS":
                continue
            if edge.sourceId in self._by_id and edge.targetId in self._by_id:
                self._parent[edge.targetId] = edge.sourceId
                self._children[edge.sourceId].append(edge.targetId)
        sibling_keys = {node.id: (self._parent.get(node.id), node.name,
                                  tuple(node.attrs.extensions.get("lexicalBlocks", ())))
                        for node in nodes}
        counts = Counter(sibling_keys.values())
        self._ambiguous_owners = {key for key, sibling in sibling_keys.items() if counts[sibling] > 1}
        self._name: dict[str, list[str]] = defaultdict(list)
        self._qualified: dict[str, list[str]] = defaultdict(list)
        self._file: dict[str, list[str]] = defaultdict(list)
        self._language: dict[str, list[str]] = defaultdict(list)
        self._signature: dict[str, list[str]] = defaultdict(list)
        self._module: dict[str, list[str]] = defaultdict(list)
        self._scope: dict[tuple[str, ...], list[str]] = defaultdict(list)
        for node in nodes:
            self._name[node.name].append(node.id)
            self._scope[self.scope_of(node.id)].append(node.id)
            self._qualified[node.qualifiedName].append(node.id)
            if node.source:
                self._file[node.source.file].append(node.id)
            if node.language:
                self._language[node.language].append(node.id)
            self._signature[node.attrs.signature or ""].append(node.id)
            container = self.module_of(node.id)
            if container:
                self._module[container].append(node.id)
        for mapping in (self._name, self._qualified, self._file, self._language, self._signature, self._module):
            for ids in mapping.values():
                ids.sort()
        for ids in self._children.values():
            ids.sort()

    @classmethod
    def from_extractions(cls, extractions) -> "SymbolIndex":
        nodes, edges = [], []
        for item in extractions:
            nodes.extend(item.nodes)
            edges.extend(item.edges)
        return cls(nodes, edges)

    def __len__(self) -> int:
        return len(self._by_id)

    def add_placeholder(self, node: Node) -> None:
        """Expose new endpoints only after all lexical/import lookups have finished."""
        if node.type != "EXTERNAL_SYMBOL" or node.id in self._by_id:
            raise ValueError("expected a new placeholder")
        self._by_id[node.id] = node
        self._name[node.name].append(node.id)
        self._qualified[node.qualifiedName].append(node.id)
        self._language[node.language].append(node.id)
        self._scope[()].append(node.id)
        self._signature[""].append(node.id)

    def __contains__(self, node_id: str) -> bool:
        return node_id in self._by_id

    def get(self, node_id: str) -> Node | None:
        return self._by_id.get(node_id)

    def all(self) -> list[Node]:
        return [self._by_id[key] for key in sorted(self._by_id)]

    def _resolve(self, ids) -> list[Node]:
        return [self._by_id[i] for i in sorted(ids) if i in self._by_id]

    def by_id(self, node_id: str) -> list[Node]:
        node = self.get(node_id)
        return [node] if node else []

    def by_name(self, name: str) -> list[Node]:
        return self._resolve(self._name.get(name, ()))

    def by_qualified_name(self, qualified: str) -> list[Node]:
        return self._resolve(self._qualified.get(qualified, ()))

    def by_file(self, path: str) -> list[Node]:
        return self._resolve(self._file.get(path, ()))

    def by_language(self, language: str) -> list[Node]:
        return self._resolve(self._language.get(language, ()))

    def by_signature(self, signature: str) -> list[Node]:
        return self._resolve(self._signature.get(signature, ()))

    def by_module(self, module_or_package: str) -> list[Node]:
        return self._resolve(self._module.get(module_or_package, ()))

    def parent_of(self, node_id: str) -> Node | None:
        parent = self._parent.get(node_id)
        return self.get(parent) if parent else None

    def children_of(self, owner_id: str) -> list[Node]:
        return self._resolve(self._children.get(owner_id, ()))

    def ancestors_of(self, node_id: str) -> list[Node]:
        chain, seen, current = [], set(), self._parent.get(node_id)
        while current and current not in seen:
            seen.add(current)
            node = self.get(current)
            if node is None:
                break
            chain.append(node)
            current = self._parent.get(current)
        return chain

    def scope_of(self, node_id: str) -> tuple[str, ...]:
        scope = []
        current = self.get(node_id)
        if current is None:
            return ()
        for node in [*reversed(self.ancestors_of(node_id)), current]:
            scope.extend(f"<block:{n}>" for n in node.attrs.extensions.get("lexicalBlocks", []))
            if node.id != node_id:
                scope.append(node.id if node.id in self._ambiguous_owners else node.name)
        return tuple(scope)

    def by_scope(self, scope: tuple[str, ...]) -> list[Node]:
        return self._resolve(self._scope.get(tuple(scope), ()))

    def module_of(self, node_id: str) -> str | None:
        node = self.get(node_id)
        if node is not None and node.type in {"MODULE", "PACKAGE"}:
            return node.qualifiedName
        for ancestor in self.ancestors_of(node_id):
            if ancestor.type in {"MODULE", "PACKAGE"}:
                return ancestor.qualifiedName
        return None

    def find(self, *, name: str | None = None, qualified_name: str | None = None,
             language: str | None = None, file: str | None = None, owner_id: str | None = None,
             signature: str | None = None) -> list[Node]:
        """Intersect explicit keys; the result is every surviving candidate, sorted by id."""
        result = None

        def meet(ids):
            nonlocal result
            current = set(ids)
            result = current if result is None else result & current

        if name is not None:
            meet(self._name.get(name, ()))
        if qualified_name is not None:
            meet(self._qualified.get(qualified_name, ()))
        if language is not None:
            meet(self._language.get(language, ()))
        if file is not None:
            meet(self._file.get(file, ()))
        if owner_id is not None:
            meet(self._children.get(owner_id, ()))
        if signature is not None:
            meet(self._signature.get(signature, ()))
        return self._resolve(result or ()) if result is not None else []
