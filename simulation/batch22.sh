#!/bin/bash
set -eu
source ../../v18i/env
export LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg)
for k in $(python3 -B - <<'PY'
from pathlib import Path
import json
for i in range(16):
 for j in [i%2,1-i%2]:
  a=json.loads((Path('runs/cross14')/str(2040+2*i+j)/'source.json').read_text())
  if a['valid']:print(a['case'])
PY
);do
 if python3 -B check21.py QA "$k";then continue;else rc=$?; [[ $rc == 3 ]] || exit "$rc";fi
 ../../env/bin/python -B episode22.py "$k" QA >../$k.log 2>&1
 python3 -B check21.py QA "$k"
done
