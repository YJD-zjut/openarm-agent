#!/bin/bash
set -eu
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
p=$1
test "$(git rev-parse HEAD)" = "$2"
git diff --quiet HEAD -- '*.py' rua_r05/protocol rua_r06
test ! -e runs/g-attempt-R06S002
test ! -e r03c_data/R06S002
test -s r01_first_xml.sha256
"$p" - <<'PY'
from r03f_open import pins,config
from r03b_keep import effects
from hashlib import sha256
import r03e_boxes
pins();config('R05W',paced=True)
print('Optional fixture closure records:',len(effects()))
for f,h in r03e_boxes.PINS.items():
    if sha256((r03e_boxes.ROOT/f).read_bytes()).hexdigest()!=h:raise ValueError(f)
PY
mkdir -p runs/r06-memory runs/r06-jobs
mkdir runs/r06-jobs/R06S002
(set -C; : > runs/r06-memory/S002.jsonl)
exec "$p" -u -m rua_r06 panda -- --id R06S002 --scene R05W  --task-file "$PWD/rua_r05/protocol/R05S005.txt"  --followup-task-file "$PWD/rua_r05/protocol/R05S003.txt"  --plan-images --duplex --memory-file "$PWD/runs/r06-memory/S002.jsonl"  --task-boundaries --point-sheet --world-delta --goal-header --asset-sources --rejected-geometry --prior-depth --dispatch-scope --directed-empty --pose-axes --compare-rolls --release-scope > runs/r06-jobs/R06S002/log 2>&1
