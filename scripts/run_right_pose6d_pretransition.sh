#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")/.."
source /opt/ros/humble/setup.bash
source generated/stage3_encoder_observer_20261109/install/setup.bash
out="$PWD/logs/right_pose6d_pretransition_$(date +%Y%m%d_%H%M%S)"
binary="$PWD/generated/pose6d_runtime/build/cartesian_outer_loop"
test -x "$binary"
python3 scripts/prepare_right_pose6d_pretransition.py "$1" "$out"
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
"$binary" --ros-args --params-file "$out/bound.yaml" -p execute:=true 2>&1 | tee "$out/motion.log"
sleep 3
cleanup
trap - EXIT
python3 - "$out" <<'PY'
import csv,json,sys
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
sys.path.insert(0,'scripts')
from local_x5_reference import ROOT,SerialChainKinematics
p=Path(sys.argv[1])
guard=json.loads((p/'guard/outcome.json').read_text())
with (p/'motion.csv').open() as f: rows=list(csv.DictReader(f))
t=np.array([float(r['elapsed_s']) for r in rows])
assert len(t)>0 and t[-1]>=21.9 and not guard['fault']
pos=np.array([[float(r[f'p{axis}_actual']) for axis in 'xyz'] for r in rows])
q=np.array([[float(r[f'q_actual{j}']) for j in range(1,8)] for r in rows])
start=(t>=1)&(t<2)
tail=t>=19
delta=(pos-pos[start].mean(axis=0))*1000
model=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','right')
base=model.forward(q[start].mean(axis=0))[:3,:3]
rot=np.array([model.forward(row)[:3,:3] for row in q])
angles=np.degrees(Rotation.from_matrix(rot@base.T).magnitude())
m=dict(completed=True,encoder_fk_only=True,actual_tail_xyz_change_mm=delta[tail].mean(axis=0).tolist(),
       actual_peak_z_range_mm=[float(delta[:,2].min()),float(delta[:,2].max())],
       peak_orientation_change_deg=float(angles.max()),
       tail_max_joint_span_deg=float(np.degrees(np.ptp(q[tail],axis=0)).max()),
       guard_fault=guard['fault'])
(p/'summary.json').write_text(json.dumps(m,indent=2)+'\n')
print(json.dumps(m,indent=2))
PY
