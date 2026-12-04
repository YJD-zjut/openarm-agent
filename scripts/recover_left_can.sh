#!/usr/bin/env bash
set -euo pipefail

# The operator must support both arms and stop bringup before running this.
if pgrep -f '^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)' >/dev/null; then
    echo 'Refusing CAN recovery: ros2_control_node is still running.'
    exit 1
fi
echo 'Recovering left can1 only. No motor commands or bringup will be started.'
sudo -v
# Check again after waiting for the password.
if pgrep -f '^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)' >/dev/null; then
    echo 'Refusing CAN recovery: a hardware driver started while waiting.'
    exit 1
fi
sudo -n ip link set can1 down
sudo -n ip link set can1 type can bitrate 1000000 dbitrate 5000000 fd on restart-ms 0
sudo -n ip link set can1 up
ip -details -statistics link show can1
echo 'CAN_RECOVERY_COMMANDS_COMPLETE: bringup remains stopped.'
