#!/usr/bin/env bash
# Exit immediately on errors, unset variables, or failed pipes
set -euo pipefail

# Resolve repository, backend virtualenv, and PID file paths dynamically
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$REPO_DIR/backend"
PYTHON="$BACKEND_DIR/.venv/bin/python"
PID_FILE="$BACKEND_DIR/data/launcher.pid"

# Print an error to stderr and show a Linux desktop notification if available
notify_error() {
  echo "Error: $1" >&2
  if command -v notify-send >/dev/null 2>&1; then
    notify-send -u critical "Moving Chlamydomonas" "$1"
  fi
}

# Handle "--stop": gracefully terminate the running backend process and remove its PID file
if [[ "${1:-}" == "--stop" ]]; then
  if [[ -f "$PID_FILE" ]]; then
    PID="$(cat "$PID_FILE")"
    if kill -0 "$PID" 2>/dev/null; then
      kill "$PID"
    fi
    rm -f "$PID_FILE"
  fi
  exit 0
fi

# Verify one-time prerequisites before launching
if [[ ! -x "$PYTHON" ]]; then
  notify_error "Backend virtual environment not found in backend/.venv."
  exit 1
fi

if [[ ! -f "$REPO_DIR/frontend/dist/index.html" ]]; then
  notify_error "Frontend build missing. Run 'npm run build' inside frontend/ first."
  exit 1
fi

# Record this process PID only if no live launcher is already running
mkdir -p "$BACKEND_DIR/data"
if ! ([[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null); then
  echo "$$" > "$PID_FILE"
fi

# Run matplotlib headless and replace the shell process with the Python launcher
export MPLBACKEND=Agg
cd "$BACKEND_DIR"
exec "$PYTHON" launch.py
