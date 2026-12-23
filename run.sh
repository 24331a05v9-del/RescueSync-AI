#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "============================================"
echo "  RescueSync AI - Starting Local Server"
echo "============================================"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 is not installed or not in PATH."
  exit 1
fi

if [ ! -x ".venv/bin/python" ]; then
  echo "[1/3] Creating virtual environment (.venv)..."
  python3 -m venv .venv
fi
PY=".venv/bin/python"

echo "[2/3] Checking Python dependencies..."
if ! "$PY" -c "import fastapi, uvicorn, joblib, pandas, sklearn" >/dev/null 2>&1; then
  echo "Installing required packages from backend/requirements.txt..."
  "$PY" -m pip install -r backend/requirements.txt
fi

echo "[3/3] Launching RescueSync AI at http://127.0.0.1:8000 ..."
(sleep 3 && (open "http://127.0.0.1:8000" 2>/dev/null || xdg-open "http://127.0.0.1:8000" 2>/dev/null || true)) &
exec "$PY" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
