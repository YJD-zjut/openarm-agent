#!/bin/bash
# New developer instance, after the frozen control and its archive finish.
set -euo pipefail
p=$1
revision=$2
test "$(git rev-parse HEAD)" = "$revision"
git diff --quiet HEAD -- '*.py' rua_r06
for unit in evorua-R06S008 evorua-R06S008-feed evorua-R06S008-post; do
    while systemctl --user is-active --quiet "$unit"; do sleep 2; done
    test "$(systemctl --user show "$unit" -p Result --value)" = success
done
fixed=/home/yjd/openarm_agent/sim_ws/hc/r06-e06-fixed/simulation/runs/b6eefc639fd749039e82f492936a6d8f
"$p" - "$fixed" <<'PY'
import json,sys
from pathlib import Path
r=Path(sys.argv[1]);es=list(map(json.loads,next(r.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
assert es[-1]['kind']=='end' and not es[-1]['unknown'] and not es[-1]['locked']
PY
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
test ! -e runs/g-attempt-R06D001
exec "$p" -u -m rua_r06.monitor_witness R06D001 blue
