#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SDK_ROOT="${OPENARM_CAN_DELIVERY_INSTALL:-$PROJECT_DIR/generated/control_validation_20261020/install_sdk}"
HW_ROOT="${OPENARM_HW_DELIVERY_INSTALL:-$PROJECT_DIR/generated/control_validation_20261020/install_hardware}"
# This entry is the original-integral baseline, not the experimental candidate.
export OPENARM_EXPERIMENTAL_JOINT1_UNWIND=0
if pgrep -f '^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)' >/dev/null; then
  echo 'Hardware driver already running; refusing duplicate startup.' >&2
  exit 1
fi
for root in "$SDK_ROOT" "$HW_ROOT"; do
  if [[ ! -f "$root/local_setup.bash" ]]; then
    echo "Missing validated overlay: $root. Rebuild it; do not fall back to old driver." >&2
    exit 1
  fi
done
for interface in can0 can1; do
  if [[ "$(<"/sys/class/net/$interface/tx_queue_len")" != 32 ]] ||
     ! ip -details link show "$interface" | rg -q 'mtu 72.*state UP'; then
    echo "$interface must be UP in CAN-FD mode with txqueuelen 32; refusing startup." >&2
    exit 1
  fi
done
set +u
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
source "$SDK_ROOT/local_setup.bash"
source "$HW_ROOT/local_setup.bash"
set -u
if [[ "$(ros2 pkg prefix openarm_hardware)" != "$HW_ROOT/openarm_hardware" ]]; then
  echo 'Hardware overlay resolution mismatch; refusing startup.' >&2
  exit 1
fi
/usr/bin/python3 "$PROJECT_DIR/scripts/check_can_motor_feedback.py" \
  --output "$PROJECT_DIR/logs/can_delivery_startup_$(date +%Y%m%d_%H%M%S).json"
echo "Starting measured-position hold from $HW_ROOT; no old trajectory replay."
exec ros2 launch openarm_bringup openarm.bimanual.launch.py \
  arm_type:=v10 use_fake_hardware:=false robot_controller:=joint_trajectory_controller \
  right_can_interface:=can0 left_can_interface:=can1 left_hand:=true right_hand:=true \
  return_to_zero_on_activate:=false gravity_compensation_enabled:=true \
  gravity_compensation_scale:=1.0 gravity_compensation_ramp_seconds:=8.0 \
  gravity_compensation_urdf_path:="$PROJECT_DIR/generated/v10_bimanual_stock_d435_gravity_candidate.urdf" \
  right_gravity_joint1_limit_nm:=8.0 right_position_integral_enabled:=true
