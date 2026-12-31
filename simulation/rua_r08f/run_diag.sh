#!/bin/bash
set -euo pipefail
p=$1
tag=$2
case "$tag" in F010|F011|F012|F013) module=rua_r08f.transfer;; F015|F016) module=rua_r08f.branch;; *) exit 2;;esac
test "$(git rev-parse HEAD)" = "$3"
git diff --quiet HEAD -- '*.py' rua_r08f
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
test ! -e runs/g-attempt-"R08$tag"
mkdir "runs/r08-jobs/R08$tag"
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..) EVORUA_R08F_LOADS=by-slot
log="runs/r08-jobs/R08$tag/log"
"$p" -u -m "$module" "$tag" >"$log" 2>&1 || { tail -12 "$log"; exit 1; }
"$p" -m "$module" report "$tag"
