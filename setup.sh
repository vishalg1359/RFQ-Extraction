#!/usr/bin/env bash
set -euo pipefail

echo "Setting up RFQ ingestion starter..."

if ! command -v python3.12 >/dev/null 2>&1; then
  echo "python3.12 is not installed."
  echo "Install it with:"
  echo "  brew install python@3.12"
  exit 1
fi

rm -rf .venv
python3.12 -m venv .venv
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements.txt

if [ ! -f ".env" ]; then
  cp .env.example .env
fi

echo "Setup complete. Run ./run.sh to start the app."