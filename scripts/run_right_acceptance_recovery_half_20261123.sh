#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
binary="$PWD/generated/pose6d_runtime/build/cartesian_outer_loop"
test -x "$binary"
out="$PWD/logs/right_acceptance_recovery_half_$(date +%Y%m%d_%H%M%S)"
mkdir "$out"
cp results/cartesian_outer_loop/pose6d_offline/right_acceptance_recovery_half_20261123/bound.yaml "$out/bound.yaml"
echo "LOG_DIR=$out"
python3 scripts/cartesian_outer_passive_guard.py --side right --output "$out/guard" >"$out/guard.log" 2>&1 &
guard=$!
cleanup() {
  kill -INT "$guard" 2>/dev/null || true
  wait "$guard" || true
}
trap cleanup EXIT
sleep 2
kill -0 "$guard"
test ! -s "$out/guard/critical_events.jsonl"
"$binary" --ros-args --params-file "$out/bound.yaml" -p execute:=true -p log:="$out/motion.csv" 2>&1 | tee "$out/motion.log"
sleep 3
cleanup
trap - EXIT
echo "RECOVERY_STAGE_COMPLETE LOG_DIR=$out"
