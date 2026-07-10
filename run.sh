#!/usr/bin/env bash
set -euo pipefail

# Run from the repo root regardless of where the script is invoked from.
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3.12}"

if [ ! -d ".venv" ]; then
  if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "Error: '$PYTHON' not found." >&2
    echo "Install it (e.g. 'brew install python@3.12') or set PYTHON=python3." >&2
    exit 1
  fi
  echo "Creating virtual environment (.venv) with $PYTHON..."
  "$PYTHON" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

echo "Installing dependencies..."
python -m pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Add your OPENAI_API_KEY (runs in stub mode until then)."
fi

echo "Starting app on http://localhost:8000 ..."
exec uvicorn app.main:app --reload
