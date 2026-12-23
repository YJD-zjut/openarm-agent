#!/bin/bash
set -eu
p=$1
test "$(git rev-parse HEAD)" = "$2"
git diff --quiet HEAD -- '*.py' rua_r05/protocol
test ! -e runs/g-attempt-R05S031
test ! -e r03c_data/R05S031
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
mkdir -p runs/r05-memory runs/r05-jobs
mkdir runs/r05-jobs/R05S031
(set -C; : > runs/r05-memory/S031.jsonl)
exec "$p" -u -m rua_r05 panda -- --id R05S031 --scene R05W  --task-file "$PWD/rua_r05/protocol/R05S005.txt"  --followup-task-file "$PWD/rua_r05/protocol/R05S003.txt"  --plan-images --duplex --memory-file "$PWD/runs/r05-memory/S031.jsonl"  --task-boundaries --point-sheet --world-delta --goal-header --asset-sources --rejected-geometry --prior-depth --dispatch-scope --directed-empty --pose-axes --compare-rolls --release-scope > runs/r05-jobs/R05S031/log 2>&1
