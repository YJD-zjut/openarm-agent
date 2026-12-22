#!/bin/bash
set -eu
p=$1
test "$(git rev-parse HEAD)" = "$2"
git diff --quiet HEAD -- '*.py' rua_r05/protocol
test ! -e runs/g-attempt-R05S015
test ! -e r03c_data/R05S015
test -s r01_first_xml.sha256
"$p" - <<'PY'
from r03f_open import pins,config
from r03b_keep import effects
from hashlib import sha256
import r03e_boxes
pins();config('R04G',paced=True)
print('Optional fixture closure records:',len(effects()))
for f,h in r03e_boxes.PINS.items():
    if sha256((r03e_boxes.ROOT/f).read_bytes()).hexdigest()!=h:raise ValueError(f)
PY
mkdir -p runs/r05-memory runs/r05-jobs
mkdir runs/r05-jobs/R05S015
(set -C; : > runs/r05-memory/S015.jsonl)
exec "$p" -u -m rua_r05 panda -- --id R05S015 --scene R04G  --task-file "$PWD/rua_r05/protocol/R05S015.txt"  --followup-task-file "$PWD/rua_r05/protocol/R05S015-followup.txt"  --duplex --memory-file "$PWD/runs/r05-memory/S015.jsonl"  --point-sheet --world-delta --goal-header --asset-sources > runs/r05-jobs/R05S015/log 2>&1
