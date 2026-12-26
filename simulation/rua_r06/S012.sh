#!/bin/bash
set -euo pipefail
p=$1
revision=$2
test "$(git rev-parse HEAD)" = "$revision"
git diff --quiet HEAD -- '*.py' rua_r06
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
test ! -e runs/g-attempt-R06S012
test ! -e runs/r06-jobs/R06S012
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
mkdir -p runs/r06-jobs/R06S012 runs/r06-memory
(set -C; : > runs/r06-memory/S012.jsonl)
exec "$p" -u -m rua_r06 panda -- --motion-monitor --id R06S012 --scene R05W --task-file "$PWD/rua_r05/protocol/R05S005.txt" --followup-task-file "$PWD/rua_r05/protocol/R05S003.txt" --plan-images --duplex --memory-file "$PWD/runs/r06-memory/S012.jsonl" --task-boundaries --point-sheet --world-delta --goal-header --asset-sources --rejected-geometry --prior-depth --dispatch-scope --directed-empty --pose-axes --compare-rolls --release-scope > runs/r06-jobs/R06S012/log 2>&1
