#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROBOT_WS=/home/yjd/openarm_ws
# Match the 2026-10-16 session with the installed wrist D435. This selects an
# existing gravity-only payload model; it does not change robot geometry/zeros.
GRAVITY_URDF="${OPENARM_GRAVITY_URDF:-$PROJECT_DIR/generated/v10_bimanual_stock_d435_gravity_candidate.urdf}"
if [[ ! -f "$GRAVITY_URDF" ]]; then
  echo "Gravity model is missing: $GRAVITY_URDF" >&2
  exit 1
fi
echo "Gravity compensation model: $GRAVITY_URDF"

if pgrep -f '^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)' >/dev/null; then
  echo 'An OpenArm hardware process is already running; startup stopped.' >&2
  exit 1
fi
set +u
source "$ROBOT_WS/scripts/activate_openarm_ws.sh"
set -u
for interface in can0 can1; do
  if ! ip -details link show "$interface" | rg -q 'mtu 72.*state UP'; then
    bash "$ROBOT_WS/scripts/configure_canfd.sh"
    break
  fi
done
/usr/bin/python3 "$PROJECT_DIR/scripts/check_can_motor_feedback.py" \
  --output "$PROJECT_DIR/logs/latest_visual_grasp_startup_feedback.json"

exec ros2 launch openarm_bringup openarm.bimanual.launch.py \
  arm_type:=v10 use_fake_hardware:=false robot_controller:=joint_trajectory_controller \
  right_can_interface:=can0 left_can_interface:=can1 left_hand:=true right_hand:=true \
  return_to_zero_on_activate:=false gravity_compensation_enabled:=true \
  gravity_compensation_scale:=1.0 gravity_compensation_ramp_seconds:=8.0 \
  gravity_compensation_urdf_path:="$GRAVITY_URDF" \
  right_gravity_joint1_limit_nm:=8.0 right_position_integral_enabled:=true
