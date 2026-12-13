#!/usr/bin/env python3
"""One-command local dev launcher: backend + frontend, Ctrl+C stops both.

    python scripts/run_dev.py [--port 8001] [--frontend-port 5173] [--no-browser]

Loads repo-root `.env` (copy `.env.example`) into the child processes,
waits for the backend health endpoint, then opens the browser.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"


def load_env_file(path: Path, env: dict[str, str]) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("\"'")
        if key and key not in env:
            env[key] = value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8001, help="backend port (default 8001)")
    parser.add_argument("--frontend-port", type=int, default=5173, help="frontend port (default 5173)")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args()

    env = dict(os.environ)
    load_env_file(ROOT / ".env", env)

    venv_py = BACKEND / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not venv_py.exists():
        print("backend/.venv missing — run setup.ps1 (Windows) or ./setup.sh first.", file=sys.stderr)
        return 2
    if not (FRONTEND / "node_modules" / "vite").exists():
        print("frontend deps missing — run: cd frontend && npm ci", file=sys.stderr)
        return 2

    procs: list[subprocess.Popen] = []

    def spawn(argv: list[str], cwd: Path) -> subprocess.Popen:
        kwargs: dict = {"cwd": cwd, "env": env}
        if os.name == "nt":  # own process group so Ctrl+C cleanup reaches children
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        proc = subprocess.Popen(argv, **kwargs)
        procs.append(proc)
        return proc

    def ensure_ollama() -> None:
        """Start a local Ollama server if installed but not responding.

        Non-fatal: deterministic SynthLM features work without any model.
        """
        url = env.get("SYNTHLM_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        def up() -> bool:
            try:
                with urllib.request.urlopen(f"{url}/api/tags", timeout=2) as resp:
                    return resp.status == 200
            except Exception:
                return False
        if up():
            return
        exe = shutil.which("ollama")
        if not exe:
            print("Note: Ollama not found - model answers disabled (deterministic features still work).")
            print("      Run setup.ps1/setup.sh to install Ollama + the SynthLM model.")
            return
        # A loopback URL inside Docker points at the container; only spawn a
        # local server for plain loopback URLs (the normal dev case).
        print(f"Ollama not responding at {url} - starting it...")
        try:
            kwargs: dict = {}
            if os.name == "nt":
                kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
            procs.append(subprocess.Popen([exe, "serve"], **kwargs))
        except OSError as exc:
            print(f"Note: could not start Ollama ({exc}); model answers disabled.")
            return
        for _ in range(30):
            if up():
                print("Ollama up.")
                return
            time.sleep(1)
        print("Note: Ollama still not responding; model answers will fail until it is started.")

    def warm_model() -> None:
        """Load the SynthLM model once so the first question is not a cold start.

        Best-effort: a missing model or a stopped Ollama only removes model
        answers, deterministic routes keep working.
        """
        if env.get("SYNTHLM_TRANSPORT", "ollama").strip().lower() != "ollama":
            return
        url = env.get("SYNTHLM_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        model = env.get("SYNTHLM_MODEL", "synthlm")
        body = json.dumps({"model": model, "prompt": "", "stream": False,
                           "keep_alive": "30m", "options": {"num_predict": 1}}).encode()
        req = urllib.request.Request(
            f"{url}/api/generate", data=body,
            headers={"Content-Type": "application/json"}, method="POST")
        print(f"Warming SynthLM model '{model}' ...")
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                if resp.status == 200:
                    print("SynthLM model warm.")
                    return
        except Exception as exc:
            print(f"Note: could not warm '{model}' ({exc}).")
            print("      Run setup.ps1/setup.sh to install Ollama + pull the model.")

    def stop_all() -> None:
        for proc in procs:
            if proc.poll() is None:
                try:
                    if os.name == "nt":
                        os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
                    else:
                        proc.terminate()
                except (OSError, ProcessLookupError):
                    pass
        for proc in procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    try:
        ensure_ollama()
        warm_model()
        print(f"Starting backend on http://127.0.0.1:{args.port} ...")
        backend = spawn([str(venv_py), "-m", "uvicorn", "app.main:app",
                         "--host", "127.0.0.1", "--port", str(args.port)], BACKEND)
        # Frontend proxy targets 8001 by default in vite.config.ts; when a
        # custom backend port is requested, point the proxy at it via env is
        # not supported by vite.config, so warn instead of silently breaking.
        if args.port != 8001:
            print(f"WARNING: vite.config.ts proxies to 8001; backend on {args.port} "
                  "will not be reached by the dev frontend. Keep --port 8001 for local dev.")
        health_url = f"http://127.0.0.1:{args.port}/api/health"
        deadline = time.time() + 60
        while time.time() < deadline:
            if backend.poll() is not None:
                print(f"Backend exited early (code {backend.returncode}). See output above.", file=sys.stderr)
                return 1
            try:
                with urllib.request.urlopen(health_url, timeout=2) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.5)
        else:
            print(f"Backend did not become healthy within 60s ({health_url}).", file=sys.stderr)
            return 1
        print("Backend healthy.")

        print(f"Starting frontend on http://127.0.0.1:{args.frontend_port} ...")
        # On Windows `npm` is npm.cmd, which CreateProcess cannot run
        # directly - it must go through cmd.exe.
        npm_cmd = shutil.which("npm") or "npm"
        if os.name == "nt":
            frontend_argv = ["cmd", "/c", npm_cmd, "run", "dev", "--",
                             "--port", str(args.frontend_port), "--host", "127.0.0.1"]
        else:
            frontend_argv = [npm_cmd, "run", "dev", "--",
                             "--port", str(args.frontend_port), "--host", "127.0.0.1"]
        frontend = spawn(frontend_argv, FRONTEND)
        url = f"http://127.0.0.1:{args.frontend_port}/codered/"
        time.sleep(3)
        if frontend.poll() is not None:
            print(f"Frontend exited early (code {frontend.returncode}). See output above.", file=sys.stderr)
            return 1
        print(f"\nOpen: {url}\nPress Ctrl+C to stop both servers.")
        if not args.no_browser:
            webbrowser.open(url)
        while True:
            if backend.poll() is not None or frontend.poll() is not None:
                print("A child process exited; stopping the other.")
                break
            time.sleep(0.5)
        return 0
    except KeyboardInterrupt:
        print("\nStopping...")
        return 0
    finally:
        stop_all()


if __name__ == "__main__":
    raise SystemExit(main())
