#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec env -u GNOME_TERMINAL_SCREEN -u GNOME_TERMINAL_SERVICE \
  gnome-terminal --window --title='Guarded Joint Zero Calibration' -- \
  bash "$PROJECT_DIR/scripts/run_guarded_zero_calibration.sh" "$@"
