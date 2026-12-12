import io
import lzma
import re
import shutil
import stat
import tempfile
import zipfile
import zlib
from pathlib import Path, PureWindowsPath
from urllib.parse import quote
from typing import Tuple

import httpx

from app.analysis.contracts import relative_path
from app.analysis.scanner import excluded_name
from app.config import (
    EXCLUDED_DIRS,
    MAX_EXTRACTED_SIZE_BYTES,
    MAX_FILE_COUNT,
    MAX_UPLOAD_SIZE_BYTES,
)


class ExtractionError(Exception):
    pass


def _is_excluded_rel_path(parts: Tuple[str, ...]) -> bool:
    return any(part in EXCLUDED_DIRS or excluded_name(part) for part in parts)


def safe_extract_zip_bytes(zip_bytes: bytes, dest_dir: Path) -> None:
    if len(zip_bytes) > MAX_UPLOAD_SIZE_BYTES:
        raise ExtractionError(
            f"ZIP archive exceeds maximum upload size of {MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)} MB."
        )

    try:
        with tempfile.TemporaryDirectory(dir=dest_dir.parent) as staging, zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            root = Path(staging) / "repo"
            root.mkdir()
            members = zf.infolist()
            if len(members) > 2 * MAX_FILE_COUNT or sum(i.file_size for i in members) > MAX_EXTRACTED_SIZE_BYTES:
                raise ExtractionError("Archive exceeds repository limits.")
            count = 0
            for info in members:
                name = info.filename.removesuffix("/")
                relative_path(name)
                rel = Path(name)
                if PureWindowsPath(name).drive or len(rel.parts) > 65:
                    raise ExtractionError("Unsafe archive path.")
                mode = stat.S_IFMT(info.external_attr >> 16)
                if mode not in {0, stat.S_IFDIR, stat.S_IFREG}:
                    raise ExtractionError("Archive contains a link or special file.")
                if info.is_dir() or _is_excluded_rel_path(rel.parts):
                    continue
                count += 1
                if count > MAX_FILE_COUNT:
                    raise ExtractionError("Repository exceeds file count limit.")
                target = root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, target.open("xb") as dst:
                    shutil.copyfileobj(src, dst, 64 * 1024)
            if not count:
                raise ExtractionError("Archive contains no eligible files.")
            entries = list(root.iterdir())
            selected = entries[0] if len(entries) == 1 and entries[0].is_dir() else root
            if dest_dir.exists() or dest_dir.is_symlink():
                raise ExtractionError("Workspace already exists.")
            selected.rename(dest_dir)
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, EOFError, zlib.error, lzma.LZMAError) as exc:
        raise ExtractionError("Invalid ZIP archive or workspace.") from exc


def parse_github_repo_slug(url_or_slug: str) -> Tuple[str, str]:
    cleaned = url_or_slug.strip().rstrip("/")
    cleaned = re.sub(r"(?:\.git)?$", "", cleaned)
    cleaned = re.sub(r"^git@github\.com:", "", cleaned)

    match = re.match(r"^(?:https?://github\.com/)?([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)$", cleaned)
    if not match or any(s in {".", ".."} for s in match.groups()):
        raise ExtractionError(
            "Invalid GitHub repository URL. Expected https://github.com/owner/repo (or owner/repo); "
            "page paths such as /tree/<branch> are not repositories — paste the repo URL and "
            "use the branch field instead."
        )
    return match.group(1), match.group(2)


async def download_github_repo(url_or_slug: str, dest_dir: Path, branch: str | None = None) -> str:
    owner, repo = parse_github_repo_slug(url_or_slug)
    repo_name = f"{owner}/{repo}"

    if branch and any(part in {"", ".", ".."} for part in branch.split("/")):
        raise ExtractionError("Invalid GitHub branch.")
    ref = "refs/heads/" + quote(branch) if branch else "HEAD"
    url = f"https://codeload.github.com/{owner}/{repo}/zip/{ref}"
    archive = bytearray()
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            async with client.stream("GET", url, headers={"Accept-Encoding": "identity"}) as resp:
                if resp.status_code != 200:
                    raise ExtractionError(f"GitHub returned HTTP {resp.status_code}.")
                async for chunk in resp.aiter_raw(64 * 1024):
                    if len(archive) + len(chunk) > MAX_UPLOAD_SIZE_BYTES:
                        raise ExtractionError("GitHub archive exceeds upload limit.")
                    archive.extend(chunk)
    except httpx.RequestError as exc:
        raise ExtractionError("Could not download repository from GitHub.") from exc
    safe_extract_zip_bytes(archive, dest_dir)
    return repo_name
