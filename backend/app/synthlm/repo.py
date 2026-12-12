"""Repository scanning: file discovery, language detection, ignore rules."""
# synthLM — made by deeptech760-stack
from __future__ import annotations

import os
from pathlib import Path

IGNORE_DIRS = {
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", "__pycache__",
    ".next", ".nuxt", "dist", "build", "out", "target", "obj", "bin", ".idea",
    ".vscode", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", "coverage",
    ".gradle", ".m2", "vendor", "Pods", ".cache", ".parcel-cache", ".turbo",
    "data",  # our own index lives here
}

LANG_BY_EXT = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".java": "java",
    ".go": "go",
    ".rb": "ruby",
    ".cs": "csharp",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".rs": "rust",
    ".php": "php",
    ".cob": "cobol",
    ".cbl": "cobol",
    ".cpy": "cobol",
    ".f": "fortran",
    ".f90": "fortran",
    ".sql": "sql",
    ".html": "html",
    ".htm": "html",
    ".md": "markdown",
    ".mdx": "markdown",
    ".sh": "shell",
    ".ps1": "powershell",
}

MAX_FILE_BYTES = 400_000
MAX_FILES = 4000

# Minified bundles and lock files are one 400 KB line: they cost tokens, produce
# no symbols, and poison retrieval. Vendor code is not the user's codebase.
SKIP_SUFFIXES = (".min.js", ".min.mjs", ".min.cjs", ".min.css", ".map")
SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
              "Cargo.lock", "composer.lock", "uv.lock"}


def is_ignored(path: Path, root: Path) -> bool:
    for part in path.relative_to(root).parts[:-1]:
        if part in IGNORE_DIRS or part.startswith("."):
            return True
    return False


def detect_lang(path: Path) -> str | None:
    return LANG_BY_EXT.get(path.suffix.lower())


def scan_repo(root: str | Path) -> dict:
    """Return {root, files:[{rel, abs, lang, size}], skipped:{reason:count}}."""
    root = Path(root).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Not a directory: {root}")

    files: list[dict] = []
    skipped = {"ignored_dir": 0, "no_lang": 0, "too_big": 0, "limit": 0, "vendor": 0}

    for dirpath, dirnames, filenames in os.walk(root):
        cur = Path(dirpath)
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in IGNORE_DIRS and not d.startswith(".") and d != "data"
        )
        for name in sorted(filenames):
            p = cur / name
            if is_ignored(p, root):
                skipped["ignored_dir"] += 1
                continue
            lang = detect_lang(p)
            if not lang:
                skipped["no_lang"] += 1
                continue
            if name in SKIP_NAMES or p.name.lower().endswith(SKIP_SUFFIXES):
                skipped["vendor"] += 1
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size > MAX_FILE_BYTES:
                skipped["too_big"] += 1
                continue
            if len(files) >= MAX_FILES:
                skipped["limit"] += 1
                continue
            files.append({"rel": p.relative_to(root).as_posix(), "abs": str(p), "lang": lang, "size": size})

    return {"root": str(root), "files": files, "skipped": skipped}


def read_text(path: str | Path) -> str:
    data = Path(path).read_bytes()
    for enc in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")
