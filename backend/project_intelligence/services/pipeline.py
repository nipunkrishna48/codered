from dataclasses import asdict
from pathlib import Path
from ..manifests.scanner import scan_manifests
from ..frameworks.base import FrameworkRegistry
from ..frameworks.detectors import NodeFrontendAdapter, PythonWebAdapter
from .workspace_guard import resolve_safe_path


def build_default_registry() -> FrameworkRegistry:
    registry = FrameworkRegistry()
    registry.register(PythonWebAdapter())
    registry.register(NodeFrontendAdapter())
    return registry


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
