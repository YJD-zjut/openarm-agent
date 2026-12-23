#!/bin/bash
set -euC
p=$1
test "$(git rev-parse HEAD)" = "$2"
git diff --quiet HEAD -- '*.py' rua_r05/protocol
"$p" - <<'PY'
from hashlib import sha256
import r03e_boxes
from r03b_keep import effects
effects()
from r03f_open import pins,config
pins(); config('R04G',paced=True)
for f,h in r03e_boxes.PINS.items():
 if sha256((r03e_boxes.ROOT/f).read_bytes()).hexdigest()!=h: raise ValueError(f)
print('R04G assets and scene config verified')
PY
mkdir runs/r05-jobs/R05S021
(set -C; : > runs/r05-memory/S021.jsonl)
exec "$p" -u -m rua_r05 panda -- --id R05S021 --scene R04G --task-file "$PWD/rua_r05/protocol/R05S016.txt" --duplex --memory-file "$PWD/runs/r05-memory/S021.jsonl" --point-sheet --world-delta --goal-header --asset-sources --rejected-geometry --prior-depth --dispatch-scope --directed-empty --pose-axes --compare-rolls > runs/r05-jobs/R05S021/log 2>&1
