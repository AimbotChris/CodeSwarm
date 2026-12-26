#!/bin/bash
# Double-click on macOS to open CodeSwarm Studio in your browser.
set -euo pipefail
cd "$(dirname "$0")"
exec ./setup.sh "$@"
