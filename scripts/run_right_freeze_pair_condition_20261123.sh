#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
binary="$PWD/generated/pose6d_runtime/build/cartesian_outer_loop"
test -x "$binary"
out="$PWD/logs/right_freeze_pair_condition_$(date +%Y%m%d_%H%M%S)"
mkdir "$out"
cp results/cartesian_outer_loop/pose6d_offline/right_freeze_pair_condition_20261123/bound.yaml "$out/bound.yaml"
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
python3 - "$out" <<'PY2'
import csv,json,sys
from pathlib import Path
out=Path(sys.argv[1])
plan=json.loads(Path('results/cartesian_outer_loop/pose6d_offline/right_freeze_pair_condition_20261123/preview.json').read_text())
guard=json.loads((out/'guard/outcome.json').read_text())
with (out/'motion.csv').open() as stream:
    rows=list(csv.DictReader(stream))
assert rows and float(rows[-1]['elapsed_s'])>=29.9 and guard['fault'] is None
with (Path(plan['matched_baseline'])/'motion.csv').open() as stream:
    baseline=next(csv.DictReader(stream))
latest=guard['final_snapshot']['latest']
wire=[latest[f'command_{j}'][1]['q'] for j in range(1,8)]
actual=[latest[f'actual_{j}'][1]['q'] for j in range(1,8)]
delta=[abs(q-float(baseline[f'q_actual{j}'])) for j,q in enumerate(actual,1)]
result=dict(completed=True,wire_matches=wire==plan['target_wire_rad'],max_actual_difference_rad=max(delta))
result['start_matches']=result['wire_matches'] and max(delta)<=.003
(out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
PY2
