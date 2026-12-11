from pathlib import Path

BLOCKED_NAMES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519"}
BLOCKED_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
MAX_READ_BYTES = 1_048_576


def resolve_safe_path(workspace_root: Path, relative_path: str) -> Path:
    root_real = workspace_root.resolve()
    candidate = (root_real / relative_path).resolve()
    if candidate != root_real and root_real not in candidate.parents:
        raise PermissionError("Path escapes approved workspace root")
    if candidate.name in BLOCKED_NAMES or candidate.suffix.lower() in BLOCKED_SUFFIXES:
        raise PermissionError("Secret or sensitive file access denied")
    return candidate


def read_safe_text(workspace_root: Path, relative_path: str, max_bytes: int = MAX_READ_BYTES) -> str:
    target = resolve_safe_path(workspace_root, relative_path)
    if not target.exists() or not target.is_file():
        raise FileNotFoundError("Requested file not found in workspace")
    if target.stat().st_size > max_bytes:
        raise ValueError("File exceeds allowed size limit")
    return target.read_text(encoding="utf-8", errors="replace")
