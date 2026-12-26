#!/usr/bin/env sh
# One-command launcher for CodeSwarm Studio (macOS & Linux).
set -eu
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  exec python3 builder/onboard.py "$@"
elif command -v python >/dev/null 2>&1; then
  exec python builder/onboard.py "$@"
else
  echo "CodeSwarm Studio needs Python 3."
  echo "Install it from https://www.python.org/downloads/ (or 'brew install python' on macOS), then re-run ./setup.sh."
  exit 1
fi
