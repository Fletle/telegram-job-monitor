#!/usr/bin/env bash
set -euo pipefail
unset PYTHONPATH PYTHONHOME
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$SCRIPT_DIR/.venv/Scripts/python.exe"
NOTIFY="$(cygpath -w "$SCRIPT_DIR/notify.py")"
exec "$PYTHON" "$NOTIFY"
