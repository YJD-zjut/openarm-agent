#!/bin/bash
# Protected single writer. CLI: bash rua_r08/route.sh "$P" R08T001A
set -euo pipefail
p=$1;tag=$2
case "$tag" in R08T001A|R08T002|R08T003|R08T004);;*) exit 2;;esac
git diff --quiet HEAD -- '*.py' rua_r08
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
test ! -e runs/g-attempt-"$tag"
mkdir runs/r08-jobs/"$tag"
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
log=runs/r08-jobs/"$tag"/log
"$p" -u -m rua_r08.route_probe "$tag" >"$log" 2>&1
root=$(grep -m1 '/runs/[0-9a-f]\{32\}$' "$log")
"$p" -m rua_r08.probe_score "$root" runs/44406922289843c38a2b31e32a5bca22 >runs/r08-jobs/"$tag"/score.json
