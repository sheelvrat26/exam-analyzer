#!/usr/bin/env bash
# Exam Analyzer — start the web app on Mac / Linux
set -e
cd "$(dirname "$0")"

if [ ! -f "venv/bin/activate" ]; then
    echo "Virtual environment not found. Please run ./setup.sh first."
    exit 1
fi

# shellcheck disable=SC1091
source venv/bin/activate

echo
echo "Starting Exam Analyzer..."
echo "The browser will open shortly. To stop, press Ctrl+C."
echo

# Open the browser after a delay; macOS uses 'open', Linux uses 'xdg-open'
(
    sleep 3
    if command -v open >/dev/null 2>&1; then
        open http://127.0.0.1:8000
    elif command -v xdg-open >/dev/null 2>&1; then
        xdg-open http://127.0.0.1:8000
    fi
) &

python -m execution.serve
