#!/usr/bin/env bash
set -eo pipefail

source /home/yjd/openarm_ws/scripts/activate_openarm_ws.sh

python3 /home/yjd/openarm_ws/src/openarm_teleop/script/add_table_scene.py \
  --frame-id openarm_body_link0 \
  --object-id front_table \
  --length 0.70 \
  --width 0.85 \
  --height 0.31 \
  --front-offset-x 0.12 \
  --center-y 0.0 \
  --floor-z 0.0
