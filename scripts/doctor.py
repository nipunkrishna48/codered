#!/usr/bin/env python3
"""Preflight check for a fresh clone: what works, what's missing, and the fix.

Run from anywhere:  python scripts/doctor.py
Exit code 0 = every ERROR-level check passed (warnings allowed, e.g. Ollama
absent — deterministic SynthLM features still work).
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"

errors = 0
warnings = 0


def ok(msg: str) -> None:
    print(f"  OK    {msg}")


def warn(msg: str, fix: str = "") -> None:
    global warnings
    warnings += 1
    print(f"  WARN  {msg}" + (f"\n        fix: {fix}" if fix else ""))


def err(msg: str, fix: str = "") -> None:
    global errors
    errors += 1
    print(f"  ERROR {msg}" + (f"\n        fix: {fix}" if fix else ""))


def section(title: str) -> None:
    print(f"\n== {title} ==")


def port_free(port: int) -> bool:
    with socket.socket() as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def main() -> int:
    print(f"Repo: {ROOT}")

    section("Runtimes")
    v = sys.version_info
    if v >= (3, 11):
        ok(f"Python {v.major}.{v.minor}.{v.micro} ({sys.executable})")
    else:
        err(f"Python {v.major}.{v.minor} is too old (need 3.11+)",
            "install https://www.python.org/downloads/ and re-run setup")
    node = shutil.which("node")
    if node:
        try:
            ver = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=10).stdout.strip()
            major = int(ver.lstrip("v").split(".")[0])
            if major >= 22 or major in (18, 20):
                ok(f"Node {ver}")
            else:
                err(f"Node {ver} unsupported by Vite 6 (need ^18, ^20 or >=22)",
                    "install Node 20 LTS from https://nodejs.org")
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            err(f"Node found but unusable ({exc})", "reinstall Node 20 LTS from https://nodejs.org")
    else:
        err("Node.js not found", "install Node 20 LTS from https://nodejs.org")

    section("Disk space (model download needs ~6 GB free)")
    try:
        free_gb = shutil.disk_usage(ROOT).free / 1e9
        if free_gb >= 6:
            ok(f"{free_gb:.1f} GB free")
        else:
            warn(f"only {free_gb:.1f} GB free", "free ~6 GB for the 3.3 GB model + deps, or skip the model download")
    except OSError as exc:
        warn(f"could not measure free space ({exc})")

    section("Backend")
    venv_py = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if venv_py.exists():
        ok(f"venv at {venv_py}")
        probe = subprocess.run(
            [str(venv_py), "-c", "import fastapi, pathspec, rank_bm25, tree_sitter; print('ok')"],
            capture_output=True, text=True, timeout=60, cwd=BACKEND)
        if probe.returncode == 0:
            ok("backend dependencies import (fastapi, pathspec, rank_bm25, tree-sitter)")
        else:
            err("backend dependencies incomplete in venv",
                f"run: {venv_py} -m pip install -r backend/requirements.txt")
    else:
        err("backend/.venv missing", "run setup.ps1 (Windows) or ./setup.sh (Linux/macOS)")

    section("Frontend")
    if (FRONTEND / "node_modules" / "vite").exists():
        ok("frontend dependencies installed")
    else:
        err("frontend/node_modules missing", "run: cd frontend && npm ci")

    section("Ports")
    for port, name in ((8001, "backend"), (5173, "frontend")):
        if port_free(port):
            ok(f"{port} ({name}) free")
        else:
            warn(f"{port} ({name}) already in use",
                 "stop the other process, or pass a different --port to scripts/run_dev.py")

    section("Model (optional but recommended)")
    ollama = shutil.which("ollama")
    ollama_url = os.environ.get("SYNTHLM_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    models: list[str] = []
    if ollama:
        ok(f"Ollama binary at {ollama}")
    else:
        warn("Ollama not on PATH", "install from https://ollama.com/download — or run setup.ps1/setup.sh")
    try:
        with urllib.request.urlopen(f"{ollama_url}/api/tags", timeout=3) as resp:
            models = [m.get("name", "") for m in json.loads(resp.read()).get("models", [])]
        ok(f"Ollama reachable at {ollama_url} ({len(models)} model(s))")
    except Exception:
        warn(f"Ollama not reachable at {ollama_url}",
             "start Ollama, or set SYNTHLM_OLLAMA_URL; deterministic features work without it")
    wanted = os.environ.get("SYNTHLM_MODEL", "synthlm")
    if models and any(m == wanted or m.startswith(wanted + ":") for m in models):
        ok(f"model '{wanted}' present")
    elif models:
        warn(f"model '{wanted}' not pulled (have: {', '.join(models) or 'none'})",
             "run setup.ps1/setup.sh, or: ollama create synthlm -f Modelfile (needs ./models/synthlm-q8_0.gguf)")
    gguf = ROOT / "models" / "synthlm-q8_0.gguf"
    expected = 3285475872
    if gguf.exists():
        size = gguf.stat().st_size
        if size == expected:
            ok(f"models/synthlm-q8_0.gguf complete ({size} bytes)")
        else:
            warn(f"models/synthlm-q8_0.gguf is {size} bytes, expected {expected} (partial download?)",
                 "re-run setup to resume the download")
    else:
        warn("models/synthlm-q8_0.gguf not downloaded yet", "run setup.ps1/setup.sh (3.3 GB, resumable)")

    section("Result")
    print(f"  errors: {errors}  warnings: {warnings}")
    if errors == 0:
        print("  Ready. Start everything with:  python scripts/run_dev.py")
    else:
        print("  Fix the ERROR items above (setup.ps1 / setup.sh does most of it).")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
