from pathlib import Path
from .base import FrameworkAdapter, FrameworkMatch
from ..services.workspace_guard import read_safe_text


class PythonWebAdapter(FrameworkAdapter):
    name = "python-web"
    category = "backend"

    def detect(self, workspace_root: Path, manifests: list[dict]) -> FrameworkMatch | None:
        evidence: list[str] = []
        for item in manifests:
            if item.get("kind") == "pyproject.toml":
                text = read_safe_text(workspace_root, item["file"]).lower()
                for pkg in ("fastapi", "flask", "django", "uvicorn"):
                    if pkg in text:
                        evidence.append(f"{item['file']}: {pkg}")
        if not evidence:
            return None
        return FrameworkMatch(
            name=self.name,
            category=self.category,
            confidence=min(0.95, 0.6 + 0.1 * len(evidence)),
            evidence=evidence,
        )


class NodeFrontendAdapter(FrameworkAdapter):
    name = "node-frontend"
    category = "frontend"

    def detect(self, workspace_root: Path, manifests: list[dict]) -> FrameworkMatch | None:
        evidence: list[str] = []
        for item in manifests:
            if item.get("kind") == "package.json":
                text = read_safe_text(workspace_root, item["file"]).lower()
                for pkg in ("react", "vite", "next", "vue"):
                    if f'"{pkg}"' in text:
                        evidence.append(f"{item['file']}: {pkg}")
        if not evidence:
            return None
        return FrameworkMatch(
            name=self.name,
            category=self.category,
            confidence=min(0.95, 0.6 + 0.1 * len(evidence)),
            evidence=evidence,
        )
