#!/bin/bash
set -eo pipefail
out=$(realpath "$1")
cd "$(dirname "$0")/.."
source /opt/ros/humble/setup.bash
source /home/yjd/openarm_ws/install/setup.bash
export ROS_DOMAIN_ID=73 ROS_LOCALHOST_ONLY=1
services=$(ros2 service list --no-daemon --spin-time 2)
if [[ $services == *"/openarm_mcp_planning/"* ]]; then exit 2; fi
log=$(mktemp)
echo "$log"
setsid ros2 launch "$PWD/planning_worker/isolated_moveit.launch.py" >"$log" 2>&1 &
host=$!
trap 'kill -TERM -- "-$host" 2>/dev/null || true; wait "$host" || true' EXIT
for i in {1..100}; do
  if grep -q PRIVATE_PLANNER_READY "$log"; then
    /usr/bin/python3 planning_worker/check_shadow.py "$out"
    exit
  fi
  if ! kill -0 "$host" 2>/dev/null; then break; fi
  sleep .2
done
tail "$log"
exit 1
