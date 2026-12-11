"""API-side approval and navigation of acquired, service-owned workspaces."""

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


def read_project_file(root: Path, path: str, files: list[dict], *, unified: bool) -> tuple[str, str]:
    node = next((n for n in files if n["type"] == "file" and n["file_path"] == path), None)
    if node is None:
        raise FileNotFoundError("Not in the project inventory")
    with scan_repository(root, OPTIONS, supplemental_types=SUPPLEMENTAL_TYPES, only_path=path) as scan:
        item = next(scan.files, None)
        if item is None:
            raise FileNotFoundError("File is no longer eligible for navigation")
        if unified and item.record.sha256 != node["metadata"].get("sha256"):
            raise ValueError("File changed since analysis")
        return item.source.data.decode(), item.record.language
