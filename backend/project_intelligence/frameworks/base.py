from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class FrameworkMatch:
    name: str
    category: str
    confidence: float
    evidence: list[str] = field(default_factory=list)


class FrameworkAdapter:
    name: str = "base"
    category: str = "general"

    def __init__(self, read_text=None):
        from ..services.workspace_guard import read_safe_text
        self.read_text = read_text or read_safe_text

    def detect(self, workspace_root: Path, manifests: list[dict]) -> FrameworkMatch | None:
        raise NotImplementedError


class FrameworkRegistry:
    def __init__(self) -> None:
        self._adapters: list[FrameworkAdapter] = []

    def register(self, adapter: FrameworkAdapter) -> None:
        self._adapters.append(adapter)

    def detect_all(self, workspace_root: Path, manifests: list[dict]) -> list[FrameworkMatch]:
        matches: list[FrameworkMatch] = []
        for adapter in self._adapters:
            found = adapter.detect(workspace_root, manifests)
            if found is not None:
                matches.append(found)
        return matches
