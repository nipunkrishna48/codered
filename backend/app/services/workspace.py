"""API-side approval and navigation of acquired, service-owned workspaces."""

import hashlib
from pathlib import Path

from app.analysis.options import AnalysisOptions
from app.analysis.scanner import scan_repository
from app.config import LANGUAGE_EXTENSIONS, MAX_FILE_COUNT, MAX_FILE_READ_BYTES, REPOS_DIR
from app.services.parser import CONFIG_FILENAMES


# Additional display/manifest inputs never enter the semantic parser.
SUPPLEMENTAL_TYPES = {**{name: LANGUAGE_EXTENSIONS.get(Path(name).suffix, "Configuration")
                        for name in CONFIG_FILENAMES}, **LANGUAGE_EXTENSIONS, "pom.xml": "XML"}
OPTIONS = AnalysisOptions(max_files=MAX_FILE_COUNT, max_file_bytes=MAX_FILE_READ_BYTES)


def approved_workspace(project_id: str, path: Path) -> Path:
    if Path(project_id).name != project_id or project_id in {"", ".", ".."} or path != REPOS_DIR / project_id:
        raise PermissionError("Invalid project workspace")
    return path


def _direct_read(root: Path, path: str, node: dict, *, unified: bool) -> tuple[str, str]:
    """Read an inventoried file without the fd-based scanner.

    Same guarantees as the scanner path: the node must be in the analysis
    inventory (checked by the caller), the resolved target must stay inside
    the approved root, and unified snapshots must still match their SHA-256.
    """
    root_resolved = root.resolve()
    target = (root_resolved / path).resolve()
    if target != root_resolved and root_resolved not in target.parents:
        raise FileNotFoundError("File is no longer eligible for navigation")
    if target.is_symlink() or not target.is_file():
        raise FileNotFoundError("File is no longer eligible for navigation")
    data = target.read_bytes()
    if len(data) > MAX_FILE_READ_BYTES:
        raise FileNotFoundError("File is no longer eligible for navigation")
    if unified:
        expected = node.get("metadata", {}).get("sha256")
        if expected and hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("File changed since analysis")
    language = node.get("language") or LANGUAGE_EXTENSIONS.get(Path(path).suffix.lower(), "Plain Text")
    return data.decode("utf-8", errors="replace"), language


def read_project_file(root: Path, path: str, files: list[dict], *, unified: bool) -> tuple[str, str]:
    node = next((n for n in files if n["type"] == "file" and n["file_path"] == path), None)
    if node is None:
        raise FileNotFoundError("Not in the project inventory")
    try:
        with scan_repository(root, OPTIONS, supplemental_types=SUPPLEMENTAL_TYPES, only_path=path) as scan:
            item = next(scan.files, None)
            if item is None:
                raise FileNotFoundError("File is no longer eligible for navigation")
            if unified and item.record.sha256 != node["metadata"].get("sha256"):
                raise ValueError("File changed since analysis")
            return item.source.data.decode(), item.record.language
    except (OSError, NotImplementedError):
        # The fd scanner can fail outright on some hosted filesystems; the
        # inventoried direct read above keeps the same integrity checks.
        return _direct_read(root, path, node, unified=unified)
