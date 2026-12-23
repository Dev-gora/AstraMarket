#!/usr/bin/env bash
# Create .venv and install the core app. No network is used by the app itself;
# pip needs network access to download packages on the first install.
set -euo pipefail
cd "$(dirname "$0")/.."

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  PYTHON=python
fi
"$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else "Python 3.11 or newer is required")'

if [ ! -d .venv ]; then
  "$PYTHON" -m venv .venv
fi
if [ -x .venv/bin/python ]; then
  VPY=.venv/bin/python
else
  VPY=.venv/Scripts/python.exe
fi
"$VPY" -m pip install --upgrade pip
if [ "${1:-}" = "--dev" ]; then
  "$VPY" -m pip install -e ".[dev]"
  echo "Install done (core + dev tools). Run: scripts/dev_check.py"
elif [ "${1:-}" = "--lock" ]; then
  "$VPY" -m pip install -e .
  "$VPY" -m pip install -r requirements-core.lock
  echo "Install done (core + lock). Run: scripts/run.sh"
else
  "$VPY" -m pip install -e .
  echo "Install done. Run: scripts/run.sh"
fi
