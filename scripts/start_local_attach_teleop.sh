#!/usr/bin/env bash
set -e
cd /home/yjd/openarm_skill_graph_demo
source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh
exec /usr/bin/python3 scripts/leader_follower_teleop.py "$@"
