#!/usr/bin/env bash
# run.sh — one command to set up and launch the AAPL Autopilot
# Usage: ./run.sh [pipeline|api|test|all]
set -e

MODE=${1:-all}
VENV=".venv"

echo "=================================================="
echo "  AAPL Corporate Finance Autopilot"
echo "  Assiduous AI Framework | Hackathon 2025"
echo "=================================================="

# ── setup ─────────────────────────────────────────────────────
if [ ! -d "$VENV" ]; then
  echo "[setup] creating virtual environment..."
  python3 -m venv $VENV
fi

source $VENV/bin/activate
echo "[setup] installing dependencies..."
pip install -q -r requirements.txt

# copy .env if not exists
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "[setup] .env created from template — add your API keys!"
fi

mkdir -p data logs output

# ── modes ─────────────────────────────────────────────────────
if [ "$MODE" = "pipeline" ] || [ "$MODE" = "all" ]; then
  echo ""
  echo "[pipeline] running full data pipeline..."
  python pipeline.py
fi

if [ "$MODE" = "test" ] || [ "$MODE" = "all" ]; then
  echo ""
  echo "[tests] running test suite..."
  pytest tests/ -v --tb=short
fi

if [ "$MODE" = "api" ] || [ "$MODE" = "all" ]; then
  echo ""
  echo "[api] starting dashboard at http://localhost:8000"
  uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
fi
