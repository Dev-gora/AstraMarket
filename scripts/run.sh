#!/usr/bin/env bash
# Start the app with Python from .venv when it exists. No network needed.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -x .venv/bin/python ]; then
  VPY=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then
  VPY=.venv/Scripts/python.exe
else
  VPY=python
fi
exec "$VPY" -m app "$@"
