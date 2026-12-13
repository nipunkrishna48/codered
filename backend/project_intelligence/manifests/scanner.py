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


def inspect_manifest(rel_path: str, raw: str) -> dict:
    kind = Path(rel_path).name
    name = None
    if kind == "package.json":
        name = json.loads(raw).get("name")
    elif kind == "pyproject.toml":
        name = tomllib.loads(raw).get("project", {}).get("name")
    elif kind == "pom.xml":
        if "<!DOCTYPE" in raw:
            raise ValueError("Manifest DTDs are not supported")
        elem = ET.fromstring(raw)
        name = elem.findtext("{http://maven.apache.org/POM/4.0.0}artifactId")
    if name is not None and (not isinstance(name, str) or len(name) > 512):
        raise ValueError("Invalid project name")
    return {"file": rel_path, "kind": kind, "name": name}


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
        findings.append(inspect_manifest(rel_path, raw))

    return findings

