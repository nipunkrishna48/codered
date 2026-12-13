import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("CODERED_DATA_DIR", BASE_DIR / "data")).absolute()
REPOS_DIR = DATA_DIR / "repos"
DB_PATH = DATA_DIR / "codebase_intel.db"

MAX_UPLOAD_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB ZIP limit
MAX_EXTRACTED_SIZE_BYTES = 120 * 1024 * 1024  # 120 MB extracted limit
MAX_FILE_COUNT = 2500
MAX_FILE_READ_BYTES = 512 * 1024  # 512 KB per source file for parsing/viewing

# --- Access control (opt-in for trusted local use) ---------------------------
# Empty token = auth disabled (local development). Set CODERED_API_TOKEN to
# require `Authorization: Bearer <token>` (or X-API-Key) on every /api route
# except /api/health. This is a single shared secret for the demo deployment,
# not per-user accounts.
API_TOKEN = os.environ.get("CODERED_API_TOKEN", "").strip()

# Explicit browser origins allowed by CORS. Comma-separated env override.
# Wildcard "*" is never combined with credentials (see main.py).
CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "CODERED_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

# User-supplied LLM provider URLs must resolve to public addresses. Local
# Ollama on loopback/private networks is a deliberate developer opt-in.
ALLOW_PRIVATE_LLM_URLS = os.environ.get("CODERED_ALLOW_PRIVATE_LLM_URLS", "") == "1"

EXCLUDED_DIRS = {
    ".git",
    ".svn",
    ".hg",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "venv",
    ".venv",
    "env",
    ".env",
    "dist",
    "build",
    "out",
    ".next",
    ".nuxt",
    "target",
    "bin",
    "obj",
    "coverage",
    ".idea",
    ".vscode",
    "vendor",
    "site-packages",
}

EXCLUDED_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg", ".webp",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".webm",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".pdf", ".zip", ".tar", ".gz", ".rar", ".7z",
    ".exe", ".dll", ".so", ".dylib", ".pyc", ".pyo", ".class", ".jar",
    ".lock", ".min.js", ".min.css", ".map", ".db", ".sqlite", ".sqlite3",
}

LANGUAGE_EXTENSIONS = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript (React)",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript (React)",
    ".java": "Java",
    ".go": "Go",
    ".rs": "Rust",
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".c": "C",
    ".h": "C/C++ Header",
    ".hpp": "C++ Header",
    ".cs": "C#",
    ".rb": "Ruby",
    ".php": "PHP",
    ".swift": "Swift",
    ".cbl": "COBOL",
    ".cob": "COBOL",
    ".cpy": "COBOL",
    ".kt": "Kotlin",
    ".scala": "Scala",
    ".sql": "SQL",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".md": "Markdown",
    ".sh": "Shell",
    ".ps1": "PowerShell",
}
