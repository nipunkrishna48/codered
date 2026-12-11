#!/bin/sh
# Isolated deployment smoke test. Not run by the normal test suite.
# Installs the pinned runtime/dev requirements into a fresh virtualenv,
# then verifies imports, resources, schema drift, and the analyzer suite.
# Usage (from backend/): sh tests/analyzer/clean_venv_smoke.sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
VENV=$(mktemp -d "${TMPDIR:-/tmp}/codered-smoke.XXXXXX")
trap 'rm -rf "$VENV"' EXIT HUP INT TERM

python3 -m venv "$VENV"
"$VENV/bin/python" -m pip install --disable-pip-version-check --quiet \
    -r "$ROOT/requirements.txt" -r "$ROOT/requirements-dev.txt"
cd "$ROOT"
PYTHONPATH=. "$VENV/bin/python" -B -m pytest -q tests/analyzer
PYTHONPATH=. "$VENV/bin/python" -B -m app.analysis.export_schema --check
PYTHONPATH=. "$VENV/bin/python" -B -c \
    'from importlib.resources import files; root = files("app.analysis").joinpath("queries"); print(sorted(p.name for p in root.iterdir() if p.name.endswith(".scm")))'
