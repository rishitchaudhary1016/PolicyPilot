#!/usr/bin/env bash
# PolicyPilot - one-command start on macOS / Linux (no Docker needed)
#   ./run.sh          start the app
#   ./run.sh build    rebuild the React frontend first
#   ./run.sh test     run the automated tests
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
  echo "[1/4] Creating Python environment .venv ..."
  python3 -m venv .venv
fi
echo "[1/4] Installing Python packages ..."
.venv/bin/python -m pip install -q --disable-pip-version-check -r backend/requirements-dev.txt

if [ "${1:-}" = "test" ]; then
  cd backend && ../.venv/bin/python -m pytest -v
  exit
fi

if [ ! -f frontend/dist/index.html ] || [ "${1:-}" = "build" ]; then
  echo "[2/4] Building the React frontend ..."
  (cd frontend && npm install --no-fund --no-audit && npm run build)
else
  echo "[2/4] Frontend already built - use './run.sh build' to rebuild."
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo "[3/4] Created .env - add GEMINI_API_KEY there for real AI answers."
fi

echo "[4/4] Starting PolicyPilot on http://localhost:8000 (Ctrl+C to stop)"
cd backend
../.venv/bin/python -m app.seed
../.venv/bin/python -m uvicorn app.main:app --port 8000
