from dataclasses import asdict
from pathlib import Path
from xml.etree.ElementTree import ParseError
from ..manifests.scanner import inspect_manifest, scan_manifests
from ..frameworks.base import FrameworkRegistry
from ..frameworks.detectors import NodeFrontendAdapter, PythonWebAdapter
from .workspace_guard import resolve_safe_path


def build_default_registry(read_text=None) -> FrameworkRegistry:
    registry = FrameworkRegistry()
    registry.register(PythonWebAdapter(read_text))
    registry.register(NodeFrontendAdapter(read_text))
    return registry


def inspect_manifest_inventory(texts: dict[str, str]) -> dict:
    """Run the existing interpretation rules over already approved manifest bytes."""
    manifests, diagnostics = [], []
    for path, raw in sorted(texts.items()):
        try:
            manifests.append(inspect_manifest(path, raw))
        except (ValueError, AttributeError, ParseError, RecursionError, OverflowError):
            diagnostics.append({"code": "INVALID_MANIFEST", "file": path})
    registry = build_default_registry(lambda _root, path: texts[path])
    return {"manifests": manifests, "diagnostics": diagnostics,
            "frameworks": [asdict(m) for m in registry.detect_all(Path("."), manifests)]}


def run_read_only_intelligence(workspace_root: Path, relative_target: str = ".") -> dict:
    target_root = resolve_safe_path(workspace_root, relative_target)
    manifests = scan_manifests(target_root)
    registry = build_default_registry()
    frameworks = [asdict(m) for m in registry.detect_all(target_root, manifests)]
    return {
        "target": str(target_root),
        "manifests": manifests,
        "frameworks": frameworks,
    }
