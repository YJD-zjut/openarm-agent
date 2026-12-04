#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
set +u
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
source "$ROOT/generated/stage3_vmax10_left_readonly_20261029/install/setup.bash"
set -u
exec /usr/bin/python3 "$ROOT/scripts/run_official_zero_measurement.py" "$@"
