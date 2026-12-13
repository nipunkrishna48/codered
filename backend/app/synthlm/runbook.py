"""Deterministic runbook: manifests in, trustworthy commands out.

No model is involved. Every command carries the manifest it came from and the
directory it must be run in, so the small model can explain it but never invent
it. Handles monorepos (frontend/ + backend/) as well as single-project roots.
"""
# synthLM — made by deeptech760-stack
from __future__ import annotations

import json
import re
from pathlib import Path

from .repo import IGNORE_DIRS, read_text

PROJECT_MANIFESTS = (
    "package.json", "pyproject.toml", "requirements.txt", "setup.py", "Pipfile",
    "pom.xml", "build.gradle", "build.gradle.kts", "go.mod", "Cargo.toml", "Gemfile",
)
COMPOSE_FILES = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")


def _read_json(path: Path):
    try:
        return json.loads(read_text(path))
    except Exception:
        return {}


def _skip(dirname: str) -> bool:
    return dirname in IGNORE_DIRS or dirname.startswith(".") or dirname == "data"


def discover_projects(root: Path) -> list[str]:
    """Relative dirs that look like a runnable project. '' means the root itself."""
    def has_manifest(p: Path) -> bool:
        return any((p / m).exists() for m in PROJECT_MANIFESTS)

    found: list[str] = [""] if has_manifest(root) else []
    for child in sorted(root.iterdir()):
        if not child.is_dir() or _skip(child.name):
            continue
        if has_manifest(child):
            found.append(child.name)
            continue
        for grand in sorted(child.iterdir()):        # ui/app, backend/service, ...
            if grand.is_dir() and not _skip(grand.name) and has_manifest(grand):
                found.append(f"{child.name}/{grand.name}")
                break
    return found


def _package_manager(root: Path) -> tuple[str, str]:
    if (root / "pnpm-lock.yaml").exists():
        return "pnpm", "pnpm-lock.yaml"
    if (root / "yarn.lock").exists():
        return "yarn", "yarn.lock"
    if (root / "bun.lockb").exists():
        return "bun", "bun.lockb"
    if (root / "package-lock.json").exists():
        return "npm", "package-lock.json"
    return "npm", "package.json (no lockfile)"


def _add(out: list[dict], cwd: str, label: str, cmd: str, why: str,
         confidence: str = "high", evidence: str = "") -> None:
    out.append({"cwd": cwd, "label": label, "cmd": cmd, "why": why,
                "confidence": confidence, "evidence": evidence})


def node_commands(root: Path, cwd: str) -> list[dict]:
    pkg_path = root / "package.json"
    if not pkg_path.exists():
        return []
    pkg = _read_json(pkg_path)
    scripts = pkg.get("scripts") or {}
    deps = {**(pkg.get("dependencies") or {}), **(pkg.get("devDependencies") or {})}
    pm, lock = _package_manager(root)

    def run(script: str) -> str:
        return f"npm run {script}" if pm == "npm" else f"{pm} {script}"

    out: list[dict] = []
    install = {"npm": "npm install", "pnpm": "pnpm install", "yarn": "yarn", "bun": "bun install"}[pm]
    _add(out, cwd, "Install (node)", install, f"{pm} detected from {lock}", evidence=lock)

    for script in ("dev", "start", "serve", "develop", "preview"):
        if script in scripts:
            _add(out, cwd, "Run locally", run(script), f'scripts.{script} = "{scripts[script]}"')
            break
    else:
        _add(out, cwd, "Run locally", "node index.js",
             "no dev/start script found", "low", "package.json")

    for script, label in (("build", "Build"), ("test", "Test"), ("lint", "Lint"),
                          ("typecheck", "Typecheck")):
        if script in scripts:
            _add(out, cwd, label, run(script), f'scripts.{script} = "{scripts[script]}"')

    for fw, note in (("next", "Next.js"), ("vite", "Vite"), ("react-scripts", "Create React App"),
                     ("@angular/core", "Angular"), ("nuxt", "Nuxt"), ("svelte", "Svelte"),
                     ("express", "Express API"), ("fastify", "Fastify API"),
                     ("@nestjs/core", "NestJS")):
        if fw in deps:
            _add(out, cwd, "Framework", "", f"{note} ({fw} in dependencies)", evidence="package.json")
            break

    ports = [int(m.group(1)) for s in scripts.values()
             if (m := re.search(r"--port[= ](\d{2,5})", str(s)))]
    ports += [3000] if "next" in deps else []
    ports += [5173] if "vite" in deps else []
    if ports:
        _add(out, cwd, "Port", "", f"likely {', '.join(map(str, sorted(set(ports))))}",
             "medium", "framework default / script flags")
    return out


def python_commands(root: Path, cwd: str) -> list[dict]:
    out: list[dict] = []
    if (root / "pyproject.toml").exists():
        _add(out, cwd, "Install (python)", "pip install -e .", "pyproject.toml present", evidence="pyproject.toml")
    elif (root / "requirements.txt").exists():
        _add(out, cwd, "Install (python)", "pip install -r requirements.txt", "requirements.txt present")
    elif (root / "setup.py").exists():
        _add(out, cwd, "Install (python)", "pip install -e .", "setup.py present", evidence="setup.py")
    else:
        return out

    entry = None
    candidates = [root / "run.py", root / "main.py", root / "app.py", root / "manage.py"]
    candidates += [p for p in sorted(root.glob("*.py"))][:20]
    for p in candidates:
        if not p.is_file():
            continue
        try:
            text = read_text(p)
        except OSError:
            continue
        if p.name == "manage.py":
            entry = (p, "python manage.py runserver", "Django manage.py")
            break
        if m := re.search(r"(\w+)\s*=\s*FastAPI\s*\(", text):
            entry = (p, f"uvicorn {p.stem}:{m.group(1)} --reload", f"FastAPI app in {p.name}")
            break
        if re.search(r"Flask\s*\(\s*__name__", text):
            entry = (p, f"flask --app {p.stem} run", f"Flask app in {p.name}")
            break
        if re.search(r"\bstreamlit\b", text) and re.search(r"st\.", text):
            entry = (p, f"streamlit run {p.name}", f"Streamlit app in {p.name}")
            break
    if entry:
        _add(out, cwd, "Run locally", entry[1], entry[2], "high", entry[0].name)
    elif (root / "run.py").exists():
        _add(out, cwd, "Run locally", "python run.py", "run.py at project root", "medium", "run.py")
    elif (root / "main.py").exists():
        _add(out, cwd, "Run locally", "python main.py", "main.py at project root", "medium", "main.py")

    if any((root / d).is_dir() for d in ("tests", "test")):
        _add(out, cwd, "Test", "pytest -q", "tests directory present", "medium", "tests/")
    return out


def java_commands(root: Path, cwd: str) -> list[dict]:
    out: list[dict] = []
    if (root / "pom.xml").exists():
        text = read_text(root / "pom.xml")
        if "spring-boot" in text:
            _add(out, cwd, "Run locally", "mvn spring-boot:run", "Spring Boot in pom.xml", evidence="pom.xml")
        _add(out, cwd, "Build", "mvn -q -DskipTests package", "Maven project", evidence="pom.xml")
    if (root / "build.gradle").exists() or (root / "build.gradle.kts").exists():
        _add(out, cwd, "Run locally", "./gradlew bootRun", "Gradle project", "medium", "build.gradle")
    return out


def go_commands(root: Path, cwd: str) -> list[dict]:
    if not (root / "go.mod").exists():
        return []
    out: list[dict] = []
    _add(out, cwd, "Build", "go build ./...", "go.mod present", evidence="go.mod")
    if (root / "main.go").exists():
        _add(out, cwd, "Run locally", "go run .", "main.go at project root", evidence="main.go")
    return out


def cobol_commands(root: Path, cwd: str) -> list[dict]:
    """GnuCOBOL: compile each PROGRAM-ID source with cobc. Fixed vs free format
    is detected per file (sequence-numbered lines mean fixed format)."""
    out: list[dict] = []
    sources: list[Path] = []
    for pat in ("*.cob", "*.cbl", "*.COB", "*.CBL"):
        sources += sorted(root.glob(pat))
    programs: list[tuple[Path, str]] = []
    for path in sources[:40]:
        try:
            text = read_text(path)
        except OSError:
            continue
        m = re.search(r"(?:PROGRAM-ID|CLASS-ID)\.\s*([A-Za-z0-9_-]+)", text, re.I)
        if m:
            programs.append((path, m.group(1)))
    for path, program in programs[:3]:
        text = read_text(path)
        fixed = any(re.match(r"^\d{6}", line) for line in text.splitlines()[:60])
        fmt = "" if fixed else " -free"
        stem = path.stem
        rel = path.relative_to(root).as_posix() if cwd == "" else path.name
        _add(out, cwd, "Build (COBOL)", f"cobc -x{fmt} {rel} -o {stem}",
             f"COBOL program {program} in {path.name}; GnuCOBOL compiler detected from source",
             "high", path.name)
        _add(out, cwd, "Run locally", f"./{stem}", f"compiled COBOL program {program}",
             "medium", path.name)
    return out


def compose_info(root: Path) -> tuple[list[dict], list[int], list[str], str]:
    found: list[tuple[Path, str]] = []
    for name in COMPOSE_FILES:
        if (root / name).exists():
            found.append((root / name, ""))
    for child in sorted(root.iterdir()):
        if child.is_dir() and not _skip(child.name):
            for name in COMPOSE_FILES:
                if (child / name).exists():
                    found.append((child / name, child.name))
    if not found:
        return [], [], [], ""
    path, cwd = found[0]
    text = read_text(path)
    commands = [{"cwd": cwd, "label": "Run with Docker", "cmd": "docker compose up",
                 "why": f"{path.relative_to(root).as_posix()} present", "confidence": "high",
                 "evidence": path.relative_to(root).as_posix()}]
    ports: list[int] = []
    services: list[str] = []
    for line in text.splitlines():
        if m := re.match(r"^\s{2}([\w.-]+):\s*$", line):
            services.append(m.group(1))
        if m2 := re.search(r"-\s*[\"']?(\d{2,5}):(\d{2,5})[\"']?", line):
            ports.append(int(m2.group(1)))
    return commands, ports, services, cwd


def env_keys(root: Path) -> list[dict]:
    keys: dict[str, str] = {}
    for candidate in (".env.example", ".env.sample", ".env.template"):
        p = root / candidate
        if p.exists():
            for line in read_text(p).splitlines():
                if m := re.match(r"^\s*([A-Z][A-Z0-9_]{2,})\s*=", line):
                    keys.setdefault(m.group(1), candidate)
    if keys:
        return [{"key": k, "evidence": v} for k, v in sorted(keys.items())][:25]

    pattern = re.compile(r"(?:process\.env\.|os\.environ\.get\(\s*['\"]|os\.getenv\(\s*['\"])([A-Z][A-Z0-9_]{2,})")
    for p in root.rglob("*"):
        if p.suffix not in {".py", ".js", ".ts", ".tsx"} or _skip(p.parent.name):
            continue
        if len(keys) >= 25:
            break
        try:
            text = read_text(p)
        except OSError:
            continue
        for m in pattern.finditer(text):
            keys.setdefault(m.group(1), p.relative_to(root).as_posix())
    return [{"key": k, "evidence": v} for k, v in sorted(keys.items())][:25]


def build_runbook(root: str) -> dict:
    r = Path(root).expanduser().resolve()
    commands: list[dict] = []
    docker, ports, services, _ = compose_info(r)
    commands += docker

    projects = discover_projects(r)
    for cwd in projects:
        proj = r / cwd if cwd else r
        commands += node_commands(proj, cwd)
        commands += python_commands(proj, cwd)
        commands += java_commands(proj, cwd)
        commands += go_commands(proj, cwd)
        commands += cobol_commands(proj, cwd)

    # COBOL sources outside manifest projects (legacy layouts) still get commands.
    covered = {c.get("cwd", "") for c in commands if c.get("label") == "Build (COBOL)"}
    if "" not in covered:
        commands += cobol_commands(r, "")
    for child in sorted(r.iterdir()):
        if child.is_dir() and not _skip(child.name) and child.name not in covered:
            if any(child.glob("*.cob")) or any(child.glob("*.cbl")):
                commands += cobol_commands(child, child.name)

    manifests = sorted({m for m in PROJECT_MANIFESTS if (r / m).exists()}
                       | {f"{p}/{m}" for p in projects if p for m in PROJECT_MANIFESTS if (r / p / m).exists()})

    return {
        "root": str(r),
        "projects": projects,
        "commands": [c for c in commands if c["cmd"] or c["label"] in ("Framework", "Port")],
        "docker": bool(docker),
        "services": services,
        "ports": sorted(set(ports) | {int(c["why"].split("likely ")[1].split(",")[0])
                                      for c in commands if c["label"] == "Port"
                                      and "likely " in c["why"]}),
        "env": env_keys(r),
        "manifests": manifests,
    }


def compact_commands(runbook: dict) -> str:
    """Grouped by project directory, so `cd frontend` cannot be dropped in the answer."""
    groups: dict[str, list[dict]] = {}
    for c in runbook["commands"]:
        if c.get("cmd"):
            groups.setdefault(c.get("cwd", ""), []).append(c)
    if not groups:
        return "- No manifest found; ask the user for the run command."

    multi = len(groups) > 1
    lines: list[str] = []
    for cwd in sorted(groups, key=lambda d: (d != "", d)):
        if multi:
            lines.append(f"[{cwd + '/' if cwd else 'repository root'}]")
        for c in groups[cwd]:
            lines.append(f"- {c['label']}: `{c['cmd']}`  |  {c['why']}")
    if runbook.get("env"):
        lines.append("- Env keys: " + ", ".join(e["key"] for e in runbook["env"][:10]))
    return "\n".join(lines)
