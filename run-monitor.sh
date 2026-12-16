#!/usr/bin/env bash
set -euo pipefail
unset PYTHONPATH PYTHONHOME
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$SCRIPT_DIR/.venv/Scripts/python.exe"
MONITOR="$(cygpath -w "$SCRIPT_DIR/monitor.py")"
exec "$PYTHON" "$MONITOR"
