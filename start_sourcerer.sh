#!/usr/bin/env bash
# Start Sourcerer on macOS (or Linux): the dashboard in the background on
# http://localhost:8501 and the capture listener in the foreground.
# Press Ctrl+C to stop both. Counterpart of start_sourcerer.bat (Windows).
set -euo pipefail
cd "$(dirname "$0")"

PY=.venv/bin/python
if [ ! -x "$PY" ]; then
    echo "No virtual environment found. Create it first:" >&2
    echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
    exit 1
fi

"$PY" -m streamlit run main.py --server.port 8501 &
UI_PID=$!
trap 'kill "$UI_PID" 2>/dev/null || true' EXIT

"$PY" hotkey_listener.py
