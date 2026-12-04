#!/usr/bin/env bash
# Run only after operator has cut motor power and returned arm to hanging pose.
set -euo pipefail
[[ ${1:-} == --power-off ]] || { echo 'Usage: bash scripts/j4_terminal_can.sh --power-off (motor power must be OFF)'; exit 1; }
cd /home/yjd/openarm_skill_graph_demo
if (( EUID != 0 )); then exec sudo bash "$0" --power-off; fi
mapfile -t old_drivers < <(pgrep -f '^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)' || true)
if (( ${#old_drivers[@]} > 1 )); then echo 'Multiple drivers: inspect before continuing'; exit 1; fi
for pid in "${old_drivers[@]}"; do
  echo "Motor power OFF confirmed by --power-off; stopping old driver PID=$pid"
  kill -INT "$pid"
  for attempt in {1..30}; do [[ ! -e /proc/$pid ]] && break; sleep .1; done
  [[ ! -e /proc/$pid ]] || { echo 'Old driver has not exited; stop here'; exit 1; }
done
right_iface=''; left_iface=''
for entry in /sys/class/net/*; do
  device=$(readlink -f "$entry/device" || true)
  case "$device" in
    */1-1.1/1-1.1:1.0) right_iface=${entry##*/} ;;
    */1-1.2/1-1.2:1.0) left_iface=${entry##*/} ;;
  esac
done
[[ -n "$right_iface" && -n "$left_iface" && "$right_iface" != "$left_iface" ]] || { echo 'Cannot identify the two reviewed USB CAN ports; no motor commands sent'; exit 1; }
ip link set "$right_iface" down
ip link set "$left_iface" down
if [[ "$right_iface" != can0 || "$left_iface" != can1 ]]; then
  ip link set "$right_iface" name oa_right_tmp
  ip link set "$left_iface" name oa_left_tmp
  ip link set oa_right_tmp name can0
  ip link set oa_left_tmp name can1
fi
for interface in can0 can1; do
  ip link set "$interface" type can bitrate 1000000 dbitrate 5000000 fd on restart-ms 0
  ip link set "$interface" txqueuelen 32
  ip link set "$interface" up
  ip -details link show "$interface"
done
echo 'CAN_READY: right=can0 USB1-1.1; left=can1 USB1-1.2; FD=1M/5M; txqueuelen=32'
echo 'No motor enable/parameter write/position command sent. Now switch motor power ON, then use terminal 2.'
