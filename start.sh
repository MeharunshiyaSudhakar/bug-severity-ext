#!/usr/bin/env bash
# Severity Triage System - start on Linux or macOS. First run makes .venv, installs packages and loads demo data.
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8000}"
PY="$(command -v python3 || command -v python)"
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' || { echo "Python 3.12 or newer is needed."; exit 1; }
if [ ! -f .venv/installed.ok ] || [ app/requirements.txt -nt .venv/installed.ok ]; then
  echo "Creating a private Python environment in .venv and installing packages (first run only)..."
  [ -x .venv/bin/python ] || "$PY" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r app/requirements.txt
  touch .venv/installed.ok
fi
VPY="$(pwd)/.venv/bin/python"
cd app/backend
if [ ! -f triage.db ]; then
  echo "Setting up the database with the demo users and the MSR 2013 history (first run only)..."
  "$VPY" -m triage.cli demo-data
  "$VPY" -m triage.cli replay
fi
echo
echo "  Severity Triage System:  http://localhost:$PORT"
echo "  Demo sign-ins (password demo1234): admin@demo.local  triager@demo.local  reporter@demo.local"
echo "  Stop with Ctrl+C."
echo
exec "$VPY" -m uvicorn api:app --host 127.0.0.1 --port "$PORT"
