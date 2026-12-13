"""Import and export bindings over inventory paths and declarations, never the filesystem."""

import posixpath
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath

from .relationships import Choice, candidates
from .contracts import ImportSite


ECMA = {"JavaScript", "TypeScript"}
TYPES = {"CLASS", "INTERFACE", "TYPE"}
EXTENSIONS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts")
REEXPORT_DEPTH = 16
REEXPORT_CANDIDATES = 32


def inside(path, directory):
    return directory == "." or path == directory or path.startswith(directory + "/")


def bindings(attrs):
    """Pairs (local spelling, original spelling); aliases on the wire are local → original."""
    remaining = Counter(attrs.names)
    for local, original in attrs.aliases.items():
        remaining[original] -= 1
        yield local, original
    for name in remaining.elements():
        yield name, name


@dataclass(frozen=True)
class Bound:
    site: ImportSite
    choice: Choice
    type_only: bool = False


class Imports:
    def __init__(self, bundle, index, hints, relationships):
        self.index = index
        self.hints = hints
        self.relationships = relationships
        self.files = {n.source.file: n for n in bundle.nodes if n.type == "FILE"}
        self.packages = {n.source.file: n.qualifiedName for n in bundle.nodes if n.type == "PACKAGE"}
        self.clean = {f.path for f in bundle.files if f.parseStatus == "parsed"}
        self.python_names = defaultdict(list)
        self.python_files = {}
        for mod in (n for n in bundle.nodes if n.type == "MODULE" and n.language == "Python"):
            path = mod.source.file
            self.python_files[path] = mod
            for root in hints.python_roots:
                if inside(path, root.path):
                    parts = list(PurePosixPath(posixpath.relpath(path, root.path)).with_suffix("").parts)
                    if parts[-1] == "__init__":
                        parts.pop()
                    self.python_names[".".join(filter(None, (root.namespace, *parts)))].append(mod)
        self.bound = defaultdict(list)
        self.reexports = defaultdict(list)
        self.python_sites = defaultdict(list)
        sites = [f for f in bundle.facts if f.kind == "IMPORT_SITE"]
        self.shadowed_loaders = {s.source.file for s in sites if s.attrs.syntaxKind in {"esm", "import_equals"}
                                 and any(local == "require" for local, _ in bindings(s.attrs))}
        for site in sites:
            if site.attrs.syntaxKind == "reexport":
                self.reexports[site.source.file].append(site)
            if site.language == "Python":
                self.python_sites[site.ownerId].append(site)
        strategies = {"Python": self.python, "JavaScript": self.ecma, "TypeScript": self.ecma,
                      "Java": self.java, "COBOL": self.cobol}
        for site in sites:
            if site.language in strategies:
                strategies[site.language](site)

    def declarations(self, owner_id, name):
        return self.index.find(owner_id=owner_id, name=name)

    def bind(self, site, name, choice, type_only=False):
        self.bound[site.ownerId, name].append(Bound(site, choice, type_only))

    def emit(self, site, choice, original=None):
        owner = self.index.get(site.ownerId)
        spelling = site.attrs.module if original is None else f"{site.attrs.module}:{original}"
        self.relationships.add(owner, "IMPORTS", spelling, choice, site.source, site, choice.support)

    def external(self, site, choice):
        module = site.attrs.module
        if choice.ids or not module or site.attrs.relativeLevel or module.startswith("."):
            return choice
        separator = "/" if site.language in ECMA else "."
        for hint in self.hints.dependencies:
            if (site.language == hint.language and inside(site.source.file, hint.scope)
                    and (module == hint.namespace or module.startswith(hint.namespace + separator))):
                node = self.relationships.placeholder(self.index.get(site.ownerId), hint.namespace, "IMPORTS", True)
                return Choice((node.id,), "resolved", "Declared external namespace in supplied hints.")
        return choice

    def python_module(self, site, module):
        level = site.attrs.relativeLevel or 0
        if not level:
            return candidates(self.python_names.get(module, ()))
        directory = posixpath.dirname(site.source.file)
        for _ in range(level - 1):
            if not directory:
                return Choice()
            directory = posixpath.dirname(directory)
        # No absolute-name lookup for a relative import. Do not cross an
        # explicitly supplied package root or treat a top-level script as a package.
        if not any(inside(directory, h.path) and (directory not in {"", h.path} or h.namespace)
                   for h in self.hints.python_roots):
            return Choice()
        stem = posixpath.join(directory, *module.split(".")) if module else directory
        paths = [stem + ".py", stem + ".pyi"] if module else []
        paths.extend(posixpath.join(stem, "__init__" + ext) for ext in (".py", ".pyi"))
        return candidates(self.python_files[p] for p in paths if p in self.python_files)

    def python_child(self, module, name):
        if not name or "." in name:
            return []
        if PurePosixPath(module.source.file).stem != "__init__":
            return []
        directory = posixpath.dirname(module.source.file)
        base = posixpath.join(directory, name) if directory else name
        paths = (base + ".py", base + ".pyi",
                 posixpath.join(base, "__init__.py"), posixpath.join(base, "__init__.pyi"))
        return [self.python_files[p] for p in paths if p in self.python_files]

    def python_exported(self, module, name, *, seen=(), depth=0):
        """Follow statically established module-level re-exports, never executing code."""
        if name == "*":
            return module
        if not module.ids:
            return Choice(reason=module.reason)
        if depth > REEXPORT_DEPTH:
            return Choice(reason="Re-export depth limit exceeded.")
        ids, supports, reasons = set(), set(), []
        unresolved = False
        for key in module.ids:
            if (key, name) in seen:
                unresolved = True
                reasons.append("Re-export cycle.")
                continue
            found = self.python_member(key, name, seen=(*seen, (key, name)), depth=depth + 1)
            ids.update(found.ids)
            supports.update(found.support)
            if found.status != "resolved":
                unresolved = True
                if found.reason:
                    reasons.append(found.reason)
        if not ids:
            return Choice(reason=module.reason or (reasons[0] if reasons else "No supported static binding."))
        if len(ids) > REEXPORT_CANDIDATES:
            return Choice(reason="Re-export candidate limit exceeded.")
        if len(ids) == 1 and not unresolved:
            return Choice(tuple(ids), "resolved", "", tuple(sorted(supports)))
        return Choice(tuple(sorted(ids)), reason=reasons[0] if reasons else "Multiple re-export bindings.",
                      support=tuple(sorted(supports)))

    def python_member(self, module_id, name, *, seen, depth):
        module = self.index.get(module_id)
        if module is None or module.source is None:
            return Choice()
        declared = self.declarations(module_id, name)
        sites = sorted(self.python_sites.get(module_id, ()), key=lambda site: site.source.startByte)
        # A wildcard import after a declaration can rebind its exposed name.
        last_star = max((site.source.startByte for site in sites
                         if any(local == "*" for local, _ in bindings(site.attrs))), default=-1)
        if declared:
            if any(node.source.startByte < last_star for node in declared):
                return Choice(reason="Wildcard import may rebind this name.")
            return candidates(declared)
        current = None
        uncertain = False
        for site in sites:
            pairs = [(local, original) for local, original in bindings(site.attrs) if local == name]
            if any(local == "*" for local, _ in bindings(site.attrs)):
                uncertain = True
                current = None
                continue
            if not pairs:
                continue
            if site.attrs.extensions.get("conditional"):
                uncertain = True
                continue
            originals = {original for _, original in pairs if original != "*"}
            if len(originals) != 1:
                uncertain = True
                continue
            original = next(iter(originals))
            if site.attrs.syntaxKind == "import":
                found = self.python_module(site, site.attrs.module)
            else:
                children = self.python_child(module, original)
                if children:
                    found = candidates(children)
                else:
                    found = self.python_exported(self.python_module(site, site.attrs.module),
                                                 original, seen=seen, depth=depth)
            if not found.ids:
                uncertain = True
                continue
            uncertain = False
            current = Choice(found.ids, found.status, found.reason,
                             (*found.support, site.id))
        if current is None or uncertain:
            if current is None and not uncertain:
                children = self.python_child(module, name)
                if children:
                    return candidates(children)
            return Choice(reason="Conditional or wildcard re-export may not establish this binding.")
        return current

    def python(self, site):
        a = site.attrs
        module = self.python_module(site, a.module)
        if a.syntaxKind == "import":
            local = next(iter(a.aliases), a.module)
            self.bind(site, local, module)
            if "." in local:
                self.bind(site, local.split(".")[0], Choice())  # Reserve the package name.
            self.emit(site, self.external(site, module))
            return
        for local, original in bindings(a):
            if original == "*":
                self.bind(site, local, Choice())
                self.emit(site, self.external(site, module) if not module.ids else module, original)
                continue
            choice = self.python_exported(module, original)
            if len(module.ids) > 1 and choice.status == "resolved":
                choice = Choice(choice.ids, reason="Multiple candidate module roots.", support=choice.support)
            self.bind(site, local, choice)
            self.emit(site, self.external(site, choice) if not module.ids else choice, original)

    def ecma_module(self, site):
        spec = site.attrs.module
        bases = []
        if spec.startswith(("./", "../")):
            bases.append(posixpath.join(posixpath.dirname(site.source.file), spec))
        else:
            for h in self.hints.path_mappings:
                if inside(site.source.file, h.scope) and (spec == h.prefix or spec.startswith(h.prefix + "/")):
                    suffix = spec[len(h.prefix):].lstrip("/")
                    if ".." not in suffix.split("/"):
                        bases.append(posixpath.join(h.target, suffix))
        paths = set()
        for base in bases:
            base = posixpath.normpath(base)
            if base == ".." or base.startswith(("../", "/")):
                continue
            ext = PurePosixPath(base).suffix
            if ext:
                paths.add(base)
                if site.language == "TypeScript" and ext in {".js", ".mjs", ".cjs"}:
                    replacements = {".js": (".ts", ".tsx"), ".mjs": (".mts",), ".cjs": (".cts",)}
                    paths.update(base[:-len(ext)] + e for e in replacements[ext])
            else:
                for e in EXTENSIONS:
                    paths.update((base + e, posixpath.join(base, "index" + e)))
        return candidates(self.files[p] for p in paths if p in self.files and self.files[p].language in ECMA)

    def exported(self, module, name, *, types=False, seen=(), budget=None):
        # Depth alone doesn't bound a diamond of star re-exports.
        if budget is None:
            budget = [256]
        budget[0] -= 1
        if budget[0] < 0:
            return Choice(reason="Re-export search budget exhausted.")
        if name == "*":
            return module
        if not module.unique:
            ids = set()
            for key in module.ids:
                choice = self.exported(Choice((key,), "resolved"), name, types=types, seen=seen, budget=budget)
                ids.update(choice.ids)
            return Choice(tuple(sorted(ids)), reason=module.reason)
        file = self.index.get(module.unique)
        if file is None or file.source.file not in self.clean:
            return Choice()
        key = file.id, name
        if key in seen or len(seen) >= 32:
            return Choice(reason="Re-export cycle or depth limit.")
        nodes = []
        for n in self.index.children_of(file.id):
            ext = n.attrs.extensions
            if name in ext.get("exportNames", ()) or (ext.get("exported") and
                    name == ("default" if ext.get("default") else n.name)):
                nodes.append(n)
        paths = [candidates(nodes)] if nodes else []
        stars = []
        for site in self.reexports[file.source.file]:
            for exposed, original in bindings(site.attrs):
                if exposed == name or (exposed == "*" and name != "default"):
                    type_only = site.attrs.extensions.get("typeOnly") or original in site.attrs.extensions.get("typeOnlyNames", ())
                    if type_only and not types:
                        paths.append(Choice(reason="Type-only re-export."))
                    else:
                        (stars if exposed == "*" else paths).append(self.exported(
                            self.ecma_module(site), name if exposed == "*" else original,
                            types=types, seen=(*seen, key), budget=budget))
        choices = paths or stars
        if len(choices) == 1:
            return choices[0]
        return Choice(tuple(sorted({i for c in choices for i in c.ids})), reason="Missing or ambiguous export.")

    def ecma(self, site):
        a = site.attrs
        module = self.ecma_module(site)
        if a.syntaxKind == "require" and (site.source.file in self.shadowed_loaders
                or a.extensions.get("bindingUncertain") or self.index.find(file=site.source.file, name="require")):
            unknown = Choice(reason="Locally declared require; loader binding unknown.")
            for local, _ in bindings(a):
                self.bind(site, local, unknown)
            self.emit(site, unknown)
            return
        pairs = list(bindings(a))
        if not pairs:
            self.emit(site, self.external(site, module))
        for local, original in pairs:
            type_only = a.extensions.get("typeOnly", False) or original in a.extensions.get("typeOnlyNames", ())
            choice = self.exported(module, original, types=type_only)
            if original == "*" and a.syntaxKind in {"require", "import_equals"}:
                exported = self.exported(module, "default")
                value = self.index.get(exported.unique)
                if value and value.attrs.extensions.get("commonJSDefault"):
                    choice = exported
            if a.syntaxKind != "reexport":
                self.bind(site, local, choice, type_only)
            self.emit(site, choice if module.ids else self.external(site, module), original)

    def cobol(self, site):
        """COPY copybooks resolve by case-insensitive file stem (COBOL names are
        case-insensitive); same-directory candidates win."""
        module = site.attrs.module.upper()
        for ext in (".CPY", ".COB", ".CBL"):
            if module.endswith(ext):
                module = module[: -len(ext)]
                break
        directory = posixpath.dirname(site.source.file)
        pool = [n for n in self.files.values()
                if n.language == "COBOL"
                and PurePosixPath(n.source.file).stem.upper() == module]
        same_dir = [n for n in pool if posixpath.dirname(n.source.file) == directory]
        choice = candidates(same_dir or pool)
        self.emit(site, choice)

    def java_types(self, qualified):
        return [n for n in self.index.by_qualified_name(qualified) if n.language == "Java" and n.type in TYPES]

    def accessible(self, node, owner):
        """Only prove visibility within the declaring type, package, or via public declarations."""
        enclosed = {p.id for p in [owner, *self.index.ancestors_of(owner.id)]}
        same_package = self.packages.get(owner.source.file) == self.packages.get(node.source.file)
        for decl in [node, *self.index.ancestors_of(node.id)]:
            if decl.type not in TYPES | {"METHOD", "FIELD"}:
                continue
            parent = self.index.parent_of(decl.id)
            if parent is None:
                return False
            mods = decl.attrs.extensions.get("modifiers", ())
            if "private" in mods and parent.id not in enclosed:
                return False
            if not same_package and "public" not in mods and parent.type != "INTERFACE":
                return False
        return True

    def java(self, site):
        a = site.attrs
        static = a.extensions.get("static")
        wildcard = a.extensions.get("wildcard")
        qualified, _, leaf = a.module.rpartition(".")
        if static and not wildcard:
            owners = self.java_types(qualified)
            nodes = [n for owner in owners for n in self.declarations(owner.id, leaf)
                     if "static" in n.attrs.extensions.get("modifiers", ())]
        elif wildcard and not static:
            nodes = [n for n in self.index.by_qualified_name(a.module) if n.type == "PACKAGE"]
        else:
            nodes = self.java_types(a.module)
        owner = self.index.get(site.ownerId)
        choice = candidates(n for n in nodes if self.accessible(n, owner))
        self.bind(site, "*" if wildcard else leaf or a.module, choice)
        self.emit(site, choice if nodes else self.external(site, choice))
