#!/bin/sh
# Isolated deployment smoke test. Not run by the normal test suite.
# Runtime only: no pytest, jsonschema or application data from the checkout.
# Usage (from backend/): sh tests/analyzer/clean_venv_smoke.sh
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
VENV=$(mktemp -d "${TMPDIR:-/tmp}/codered-smoke.XXXXXX")
trap 'rm -rf "$VENV"' EXIT HUP INT TERM

"${PYTHON:-python3}" -m venv "$VENV"
"$VENV/bin/python" -m pip install --disable-pip-version-check --quiet \
    -r "$ROOT/requirements.txt"
"$VENV/bin/python" -m pip check
cd "$VENV"
export PYTHONPATH="$ROOT"
export CODERED_DATA_DIR="$(pwd -P)/app-data"
unset OPENAI_API_KEY GEMINI_API_KEY LLM_API_KEY
"$VENV/bin/python" -B - <<'PY'
from importlib.resources import files
from app.analysis.parsers import ParserRegistry
from app.analysis.query import DECLARATIONS, RECOVERED_DEFINITIONS, SITE_QUERIES
registry = ParserRegistry.core()
for variant, backend in registry.registered():
    assert registry.availability(variant, backend).availability == "available", (variant, backend)
resources = {*DECLARATIONS.values(), RECOVERED_DEFINITIONS, *SITE_QUERIES.values()}
assert len(resources) == 6
assert all(files("app.analysis").joinpath("queries", r.filename).read_bytes().strip() for r in resources)
PY
"$VENV/bin/python" -B "$ROOT/tests/integration_demo.py"
"$VENV/bin/python" -B "$ROOT/tests_smoke.py"
