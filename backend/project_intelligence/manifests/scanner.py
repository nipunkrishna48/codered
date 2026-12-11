from pathlib import Path
import json
import tomllib
import xml.etree.ElementTree as ET
from ..services.workspace_guard import read_safe_text

MANIFEST_NAMES = {
    "package.json",
    "pyproject.toml",
    "pom.xml",
    "docker-compose.yml",
    "compose.yml",
}
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}


def scan_manifests(workspace_root: Path) -> list[dict]:
    root_real = workspace_root.resolve()
    findings: list[dict] = []

    for path in root_real.rglob("*"):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if not path.is_file() or path.name not in MANIFEST_NAMES:
            continue

        rel_path = path.relative_to(root_real).as_posix()
        raw = read_safe_text(root_real, rel_path)
        info: dict = {"file": rel_path, "kind": path.name, "name": None}

        if path.name == "package.json":
            data = json.loads(raw)
            info["name"] = data.get("name")
        elif path.name == "pyproject.toml":
            data = tomllib.loads(raw)
            info["name"] = data.get("project", {}).get("name")
        elif path.name == "pom.xml":
            elem = ET.fromstring(raw)
            art = elem.find("{http://maven.apache.org/POM/4.0.0}artifactId")
            info["name"] = art.text if art is not None else None

        findings.append(info)

    return findings

