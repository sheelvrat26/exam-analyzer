#!/usr/bin/env bash
# Exam Analyzer — one-time setup for Mac / Linux
set -e
cd "$(dirname "$0")"

echo
echo "=== Exam Analyzer setup ==="
echo

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is not installed."
    echo "Install Python 3.10+ from https://www.python.org/downloads/ (or 'brew install python' on Mac)"
    exit 1
fi

python3 --version

if [ ! -f "venv/bin/activate" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv venv
fi

echo "Installing Python packages..."
# shellcheck disable=SC1091
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "Created .env file with default settings."
fi

echo
echo "============================================================"
echo "Setup complete."
echo
echo "Next steps:"
echo "  1. Open LM Studio and start its local server."
echo "  2. Run ./run.sh to launch the app."
echo "============================================================"
