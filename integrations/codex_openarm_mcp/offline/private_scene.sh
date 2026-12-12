#!/bin/bash
set -eo pipefail
if [[ ${1:-} == --protected ]]; then
  out=
else
  out=$(realpath "${1:?supply shadow directory or --protected}")
fi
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
    if [[ -z $out ]]; then
      check=(/usr/bin/python3 -B ../../scripts/check_protected_scene.py --isolated)
      rc=0
      first=$("${check[@]}") || rc=$?
      echo "$first"
      [[ $rc == 1 && $first == *'"status": "missing"'* ]] || exit 1
      for expected in restored verified; do
        row=$("${check[@]}" --restore-missing --confirmed-idle)
        echo "$row"
        [[ $(/usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])' <<< "$row") == "$expected" ]] || exit 1
      done
      "${check[@]}"
    else
      /usr/bin/python3 planning_worker/check_shadow.py "$out"
    fi
    exit
  fi
  if ! kill -0 "$host" 2>/dev/null; then break; fi
  sleep .2
done
tail "$log"
exit 1
