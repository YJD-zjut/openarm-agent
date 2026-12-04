#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 1 || ( "${1:-}" != --apply && "${1:-}" != --queue-only ) ]]; then
  echo "Usage: bash $0 --apply|--queue-only (driver must be stopped; no motor commands sent)" >&2
  exit 1
fi
if pgrep -f '^/opt/ros/[^/]+/lib/controller_manager/ros2_control_node( |$)' >/dev/null; then
  echo 'Hardware driver running; refusing interface reconfiguration.' >&2
  exit 1
fi
if (( EUID != 0 )); then
  exec sudo bash "$0" "$1"
fi
for interface in can0 can1; do
  ip link show "$interface" >/dev/null
done
if [[ "$1" == --queue-only ]]; then
  for interface in can0 can1; do
    ip link set dev "$interface" txqueuelen 32
    [[ "$(<"/sys/class/net/$interface/tx_queue_len")" == 32 ]]
    ip -details link show "$interface"
  done
  echo 'Only CAN queue lengths changed; no interface-down, bitrate, motor enable or motion command.'
  exit 0
fi
for interface in can0 can1; do
  ip link set dev "$interface" down
  ip link set dev "$interface" type can bitrate 1000000 dbitrate 5000000 fd on
  ip link set dev "$interface" txqueuelen 32
  ip link set dev "$interface" up
  ip -details link show "$interface"
done
echo 'CAN-FD ready; no motor enable or movement command was sent.'
