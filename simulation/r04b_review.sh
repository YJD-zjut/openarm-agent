#!/usr/bin/env bash
# Offline only. Run with the existing Panda Python, no controller or VLM service.
set -euo pipefail
cd "$(dirname "$0")"
p=$(command -v "${1:-python3}")
p=$(realpath -s "$p")
base=ca96f325552598a00181c062b8579bb5d0a8f681
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp/R01/a0" "$tmp/project/simulation"
echo 'b558e8543980686b375878c8df44de4ba07cf452bcdc0eed33ffb644dc474770  r04b_checks/a0-views.json' | sha256sum -c -
cp r04b_checks/a0-views.json "$tmp/R01/a0/views.json"
git archive "$base" -- '*.py' 'r03c_data/R04S2*' 'r03c_data/*.b64' 'r04b_checks' | tar -x -C "$tmp/project/simulation"
cd ..
git archive "$base" docs/v25_calibration/TRANSFORMS.json config/scene/measured_20261130.json src integrations/codex_openarm_mcp/src deploy/monitor | tar -x -C "$tmp/project"
cd "$tmp/project/simulation"
unset OPENARM_SIM_ROOT
export PYTHONPATH=.:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
check() {
  local name=$1
  shift
  "$p" "$@" | cmp - "r04b_checks/$name.json"
  echo "$name verified"
}
check totals r04b_totals.py
for n in 235 236; do
  check "tasks$n" r04b_tasks_score.py "R04S$n"
  check "delivery$n" r04b_delivery.py "R04S$n"
done
check timing61 r04b_timing.py R04S{261..264}
