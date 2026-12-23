#!/bin/bash
# Run only after the actual trial has ended. Never dispatch or restart.
set -eu
export PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
python_path=/home/yjd/openarm_agent/sim_ws/v10/benchmark/bin/python
run_path=$(head -1 runs/r05-jobs/R05S031/log)
"$python_path" - "$run_path" <<'PY'
import json,sys
from pathlib import Path
root=Path(sys.argv[1]);ledger,=root.glob('?'*32+'.jsonl')
assert json.loads(ledger.read_bytes().splitlines()[-1])['kind']=='end','trial unfinished'
assert root.resolve().parent==Path('runs').resolve() and len(root.name)==32 and all(c in '0123456789abcdef' for c in root.name)
events=list(map(json.loads,ledger.read_bytes().splitlines()))
cfg,=[e for e in events if e['kind']=='r05_config']
assert cfg['tag']=='R05S031' and cfg['scene']=='R05W'
PY
out_path="$PWD/rua_r05/results/S031"
mkdir -p "$out_path"
for item in goal_delivery:goal ordered_placements:placements completed_run:audit axis_delivery:delivery; do
 OPENBLAS_NUM_THREADS=1 "$python_path" -m rua_r05.${item%:*} "$run_path" >"$out_path/${item#*:}.json"
done
"$python_path" rua_r05/results/S023/boundaries.py "$run_path" >"$out_path/boundaries.json"
(
 cd runs
 find "${run_path##*/}" -type f -print0|sort -z|xargs -0 sha256sum >"$out_path/originals.sha256"
 tar -cJf "$out_path/evidence.tar.xz" "${run_path##*/}" g-attempt-R05S031 r05-jobs/R05S031/log r05-memory/S031.jsonl
 tar -dJf "$out_path/evidence.tar.xz"
)
(cd "$out_path";sha256sum evidence.tar.xz >evidence.sha256)
