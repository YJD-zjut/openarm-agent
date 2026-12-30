#!/bin/bash
set -euo pipefail
p=$1;tag=$2
case "$tag" in R08T005|R08T006);;*) exit 2;;esac
git diff --quiet HEAD -- '*.py' rua_r08
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
test ! -e runs/g-attempt-"$tag"
mkdir runs/r08-jobs/"$tag"
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
log=runs/r08-jobs/"$tag"/log
"$p" -u -m rua_r08.release_pair "$tag" >"$log" 2>&1
root=$(grep -m1 '/runs/[0-9a-f]\{32\}$' "$log")
"$p" -m rua_r08.release_pair score "$root" >runs/r08-jobs/"$tag"/score.json
