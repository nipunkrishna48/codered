"""Fresh-clone simulation: copy the shipped tree to a temp dir the way a new
user would receive it (no .venv, no node_modules, no data/, no model file,
no dist), then

  1. audit shipped sources for machine-specific absolute paths,
  2. byte-compile all backend Python,
  3. boot the copied backend against a temp data dir and run a real flow:
     health -> demo project -> graph -> SynthLM state/index (no Ollama
     required) -> zip upload of a tiny repo -> files -> delete project.

Run inside an environment with backend deps installed, e.g. Docker:
  docker run --rm -v "$PWD:/repo" -w /repo python:3.12-slim sh -c \
    "pip install -q -r backend/requirements.txt && python tests/e2e/fresh_clone_check.py"
"""
from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

SRC = Path(__file__).resolve().parents[2]
EXCLUDE_DIRS = {".git", ".venv", "node_modules", "__pycache__", "data", "dist"}
FORBIDDEN = (r"E:\claude-lab", r"C:\Users\deep", "/Users/deep", "/home/deep")


def copy_tree(dst: Path) -> None:
    def ignore(directory: str, names: list[str]) -> list[str]:
        skip = [n for n in names if n in EXCLUDE_DIRS]
        if Path(directory) == SRC:
            skip += [n for n in names if n == "models"]  # downloaded payload, root only
        if Path(directory) == SRC / "backend":
            skip += [n for n in names if n == ".pytest_cache"]
        return skip

    shutil.copytree(SRC, dst, ignore=ignore)
    # The GGUF is fetched by setup; a fresh clone has no models/ payload.
    for gguf in (dst / "models").glob("*.gguf") if (dst / "models").exists() else []:
        gguf.unlink()


def audit_paths(root: Path) -> list[str]:
    offenders = []
    targets = [root / "backend" / "app", root / "frontend" / "src", root / "scripts"]
    files = [p for t in targets if t.exists() for p in t.rglob("*") if p.is_file()]
    files += [root / n for n in ("setup.ps1", "setup.sh", "Modelfile") if (root / n).exists()]
    for path in files:
        if "assets" in path.parts and path.suffix == ".json":
            continue  # vendored eval fixtures may mention other machines' paths in text
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for needle in FORBIDDEN:
            if needle in text:
                offenders.append(f"{path.relative_to(root)}: contains {needle}")
    return offenders


def main() -> int:
    failures: list[str] = []
    with tempfile.TemporaryDirectory() as td:
        clone = Path(td) / "codered-fresh"
        copy_tree(clone)
        print(f"[copy] fresh tree at {clone} "
              f"({sum(f.stat().st_size for f in clone.rglob('*') if f.is_file()) / 1e6:.1f} MB)")

        offenders = audit_paths(clone)
        if offenders:
            failures += offenders
            print("[paths] FAIL"); [print("  ", o) for o in offenders]
        else:
            print("[paths] OK - no machine-specific absolute paths in shipped source")

        proc = subprocess.run(
            [sys.executable, "-m", "compileall", "-q", str(clone / "backend" / "app"),
             str(clone / "scripts")], capture_output=True, text=True)
        if proc.returncode:
            failures.append("compileall failed")
            print("[compile] FAIL\n", proc.stderr[-2000:])
        else:
            print("[compile] OK - backend + scripts byte-compile")

        # Boot the copied backend in a subprocess with its own temp data dir,
        # exactly like a first run after `pip install -r requirements.txt`.
        driver = clone / "_fresh_driver.py"
        driver.write_text(textwrap_driver(), encoding="utf-8")
        env = {**os.environ, "PYTHONPATH": str(clone / "backend"),
               "CODERED_DATA_DIR": str(clone / "backend" / "data")}
        proc = subprocess.run([sys.executable, str(driver)], cwd=clone / "backend",
                              env=env, capture_output=True, text=True, timeout=600)
        print(proc.stdout)
        if proc.returncode:
            failures.append("backend flow failed")
            print("[flow] FAIL\n", proc.stderr[-3000:])
        else:
            print("[flow] OK - health/demo/graph/zip/delete all completed in the fresh copy")

    if failures:
        print(f"\nFRESH-CLONE CHECK FAILED ({len(failures)} problem(s))")
        return 1
    print("\nFRESH-CLONE CHECK PASSED")
    return 0


def textwrap_driver() -> str:
    return '''
import io, zipfile
from fastapi.testclient import TestClient
from app.database import init_db
from app.main import app

init_db()  # what uvicorn startup does; TestClient without a context manager skips lifespan
client = TestClient(app, raise_server_exceptions=True)
r = client.get("/api/health"); assert r.status_code == 200, r.text
print("health:", r.json())

r = client.post("/api/projects/demo"); assert r.status_code == 200, r.text
demo = r.json()["id"]
r = client.get(f"/api/projects/{demo}/graph"); assert r.status_code == 200, r.text
print("demo graph nodes:", len(r.json().get("nodes", [])))

# SynthLM without Ollama: state + deterministic index must still work.
r = client.post(f"/api/projects/{demo}/synthlm/index", json={"rebuild": True})
assert r.status_code == 200, r.text
print("synthlm indexed:", r.json().get("indexed"), r.json().get("stats"))

buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("tiny/app.py", "def hello():\\n    return 42\\n")
    z.writestr("tiny/README.md", "# tiny\\n")
r = client.post("/api/projects/upload", files={"file": ("tiny.zip", buf.getvalue(), "application/zip")})
assert r.status_code == 200, r.text
uploaded = r.json()["id"]
r = client.get(f"/api/projects/{uploaded}/files"); assert r.status_code == 200, r.text
print("uploaded files:", [f.get("path") for f in r.json() if isinstance(f, dict)][:5])

r = client.delete(f"/api/projects/{uploaded}"); assert r.status_code == 200, r.text
r = client.get(f"/api/projects/{uploaded}"); assert r.status_code == 404, r.text
print("delete: OK")
print("DRIVER OK")
'''


if __name__ == "__main__":
    raise SystemExit(main())
