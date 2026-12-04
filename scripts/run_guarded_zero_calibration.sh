#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
set +u
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
set -u
exec /usr/bin/python3 "$PROJECT_DIR/scripts/guarded_zero_calibration.py" "$@"
