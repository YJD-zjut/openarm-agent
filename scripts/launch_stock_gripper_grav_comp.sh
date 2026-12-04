#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WS_DIR=/home/yjd/openarm_ws
URDF_PATH="$PROJECT_DIR/generated/v10_bimanual_stock_right_gravity.urdf"

if [[ "${1:-}" != "right_arm" || "${2:-}" != "can0" ]]; then
    echo "Usage: bash scripts/launch_stock_gripper_grav_comp.sh right_arm can0" >&2
    exit 2
fi

exec 9>/tmp/openarm_right_stock_grav_comp.lock
if ! flock -n 9; then
    echo "Right-arm gravity compensation is already running." >&2
    exit 1
fi
if pgrep -x gravity_comp >/dev/null; then
    echo "Another gravity_comp process is running; refusing to share CAN." >&2
    exit 1
fi

set +u
source "$WS_DIR/install/setup.bash"
set -u
/usr/bin/python3 "$PROJECT_DIR/scripts/prepare_stock_gripper_gravity_urdf.py" --output "$URDF_PATH"
check_urdf "$URDF_PATH" >/dev/null
echo "Using stock right gripper gravity model (no wrist camera or mount)."
exec "$WS_DIR/build/openarm_teleop/gravity_comp" right_arm can0 "$URDF_PATH"
