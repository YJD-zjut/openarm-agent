#!/usr/bin/env bash
set -e -o pipefail
cd /home/yjd/openarm_skill_graph_demo

check_no_driver() {
    if pgrep -f '^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)' >/dev/null; then
        echo 'Refusing duplicate bringup: hardware driver already running.'
        exit 1
    fi
}
check_no_driver
echo 'Starting left gravity-compensation leader (can1), right position hold (can0).'
echo 'Automatic return-to-zero is disabled. Teleoperation will NOT be started.'
sudo -v
check_no_driver
for interface in can0 can1; do
    sudo -n ip link set "$interface" down
    sudo -n ip link set "$interface" type can bitrate 1000000 dbitrate 5000000 fd on restart-ms 0
    sudo -n ip link set "$interface" up
done
/usr/bin/python3 -c "from src.teleop.can_link_guard import CanLinkGuard; CanLinkGuard({'leader':'can1','follower':'can0'}).check()"
/usr/bin/python3 scripts/check_can_motor_feedback.py
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
check_no_driver
exec ros2 launch openarm_bringup openarm.bimanual.launch.py \
    arm_type:=v10 use_fake_hardware:=false \
    robot_controller:=joint_trajectory_controller \
    right_can_interface:=can0 left_can_interface:=can1 \
    left_hand:=true right_hand:=true return_to_zero_on_activate:=false \
    gravity_compensation_enabled:=true gravity_compensation_scale:=0.90 \
    gravity_compensation_ramp_seconds:=2.0 \
    gravity_compensation_urdf_path:=/home/yjd/openarm_ws/generated/v10_bimanual.urdf \
    left_measured_position_gravity_compensation_mode:=true
