#!/usr/bin/env bash
# One-command local setup for CodeAtlas Intel + SynthLM (Linux/macOS).
#
#   1. Checks Python 3.11+
#   2. Installs Ollama if missing (official install script)
#   3. Downloads the SynthLM GGUF from Hugging Face (public repo — no account
#      or token needed) into ./models with resume + size verification
#   4. Creates the `synthlm` Ollama model from ./Modelfile
#   5. Creates backend/.venv and installs backend requirements
#   6. Optionally installs frontend dependencies (npm ci)
#
# Usage: ./setup.sh [--with-base-model] [--skip-frontend] [--dry-run]
set -euo pipefail

WITH_BASE=0
SKIP_FRONTEND=0
DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --with-base-model) WITH_BASE=1 ;;
    --skip-frontend) SKIP_FRONTEND=1 ;;
    --dry-run) DRY_RUN=1 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
MODEL_URL="https://huggingface.co/spectrX/synthlm/resolve/main/synthlm-q8_0.gguf"
MODEL_FILE="$ROOT/models/synthlm-q8_0.gguf"
EXPECTED_BYTES=3285475872  # synthlm-q8_0.gguf totalFileSize per HF API (Dec 2026)

step() { printf '\n==> %s\n' "$*"; }
run() {
  if [ "$DRY_RUN" = "1" ]; then printf '[dry-run] %s\n' "$*";
  else "$@"; fi
}

# --- 1. Python 3.11+ --------------------------------------------------------
step "Checking Python 3.11+"
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then
    if "$c" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
      PY="$c"; break
    fi
  fi
done
if [ -z "$PY" ]; then
  echo "Python 3.11+ not found. Install it (https://www.python.org/downloads/) and re-run." >&2
  exit 1
fi
echo "    using: $PY ($("$PY" --version))"

# --- 2. Ollama --------------------------------------------------------------
step "Checking Ollama"
if ! command -v ollama >/dev/null 2>&1; then
  run "curl -fsSL https://ollama.com/install.sh | sh"
  if [ "$DRY_RUN" != "1" ]; then
    export PATH="$HOME/.local/bin:$PATH"
    command -v ollama >/dev/null 2>&1 || { echo "Ollama install finished but 'ollama' not on PATH." >&2; exit 1; }
  fi
fi
echo "    using: $(command -v ollama || echo ollama)"

# --- 3. Model download (public HF repo — no account/token needed) -----------
step "Downloading SynthLM model (3.3GB, resumes if interrupted)"
mkdir -p "$(dirname "$MODEL_FILE")"
PRESENT=0
[ -f "$MODEL_FILE" ] && PRESENT=$(stat -c%s "$MODEL_FILE" 2>/dev/null || stat -f%z "$MODEL_FILE")
if [ "$PRESENT" = "$EXPECTED_BYTES" ]; then
  echo "    already complete ($PRESENT bytes)"
else
  [ "$PRESENT" != "0" ] && echo "    resuming from $PRESENT bytes"
  run "curl -L -C - -o $MODEL_FILE $MODEL_URL"
  if [ "$DRY_RUN" != "1" ]; then
    SIZE=$(stat -c%s "$MODEL_FILE" 2>/dev/null || stat -f%z "$MODEL_FILE")
    if [ "$SIZE" != "$EXPECTED_BYTES" ]; then
      echo "WARNING: size mismatch: got $SIZE bytes, expected $EXPECTED_BYTES. Re-run to resume." >&2
    else
      echo "    verified: $SIZE bytes"
    fi
  fi
fi

# --- 4. Create Ollama model ---------------------------------------------------
step "Creating Ollama model 'synthlm'"
run ollama create synthlm -f "$ROOT/Modelfile"
if [ "$WITH_BASE" = "1" ]; then
  step "Pulling base model 'synthlm-base' (qwen2.5-coder:3b, ~1.9GB)"
  run ollama pull qwen2.5-coder:3b-instruct-q4_K_M
  run ollama cp qwen2.5-coder:3b-instruct-q4_K_M synthlm-base
fi

# --- 5. Backend venv ------------------------------------------------------------
step "Setting up backend virtual environment"
run "$PY -m venv backend/.venv"
if [ "$DRY_RUN" != "1" ]; then
  ./backend/.venv/bin/pip install -r backend/requirements.txt
fi

# --- 6. Frontend deps -------------------------------------------------------------
if [ "$SKIP_FRONTEND" != "1" ]; then
  step "Installing frontend dependencies (npm ci)"
  if command -v npm >/dev/null 2>&1; then
    run "npm ci in frontend/"
    if [ "$DRY_RUN" != "1" ]; then
      (cd frontend && npm ci)
    fi
  else
    echo "WARNING: npm not found — install Node.js 18+ from https://nodejs.org then run: cd frontend && npm ci" >&2
  fi
fi

cat <<'EOF'

==> Done. Run the app (two terminals):

  Terminal 1 (backend):
    cd backend
    ./.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8001

  Terminal 2 (frontend):
    cd frontend
    npm run dev
    then open http://localhost:5173/codered/

Ollama must be running for model answers. Deterministic features work without it.
EOF
