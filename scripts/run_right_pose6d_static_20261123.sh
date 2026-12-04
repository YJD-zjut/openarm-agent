#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
binary="$PWD/generated/pose6d_runtime/build/cartesian_outer_loop"
test -x "$binary"
config="${1:-results/cartesian_outer_loop/pose6d_offline/right_static_20261123/bound.yaml}"
test -r "$config"
out="$PWD/logs/right_pose6d_static_$(date +%Y%m%d_%H%M%S)"
mkdir "$out"
cp -- "$config" "$out/bound.yaml"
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
python3 - "$out" <<'PY'
import csv, json, math, statistics, sys
from pathlib import Path
out = Path(sys.argv[1])
guard = json.loads((out/'guard/outcome.json').read_text())
with (out/'motion.csv').open() as stream:
    rows = list(csv.DictReader(stream))
assert rows and float(rows[-1]['elapsed_s']) >= 11.9 and guard['fault'] is None
tail = [r for r in rows if float(r['elapsed_s']) >= 9]
position = lambda r: 1000 * math.sqrt(sum(float(r[k])**2 for k in ('ex','ey','ez')))
m = dict(completed=True, guard_fault=guard['fault'],
         start_position_error_mm=position(rows[0]),
         tail_position_error_mm=statistics.mean(map(position, tail)),
         start_orientation_error_deg=math.degrees(float(rows[0]['orientation_rad'])),
         tail_orientation_error_deg=statistics.mean(math.degrees(float(r['orientation_rad'])) for r in tail))
(out/'summary.json').write_text(json.dumps(m, indent=2)+'\n')
print(json.dumps(m, indent=2))
PY
