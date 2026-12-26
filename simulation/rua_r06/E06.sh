#!/bin/bash
set -eu
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
p=$1
id=$3
task=signal_task
extra=()
case "$id" in
    S036) signal=steady mode=latest-live task=air_task extra=(--motion-monitor);;
    S037) signal=steady mode=latest-serial task=air_task extra=(--motion-monitor);;
    S038) signal=airother mode=latest-live task=air_task extra=(--motion-monitor);;
    S039) signal=airother mode=latest-serial task=air_task extra=(--motion-monitor);;
    S034) signal=aircue mode=latest-live task=air_task extra=(--motion-monitor);;
    S035) signal=aircue mode=latest-serial task=air_task extra=(--motion-monitor);;
    S032) signal=cue mode=frame-live task=draft_task extra=(--motion-monitor);;
    S033) signal=cue mode=frame-serial task=draft_task extra=(--motion-monitor);;
    S031) signal=cue mode=early-pull task=draft_task extra=(--motion-monitor --followup-task-file "$PWD/rua_r06/next_cube.txt");;
    S030) signal=cue mode=early-pull task=draft_task extra=(--motion-monitor);;
    S027) signal=cue mode=early-live task=draft_task extra=(--motion-monitor);;
    S028) signal=cue mode=early-serial task=draft_task extra=(--motion-monitor);;
    S029) signal=other mode=early-live task=draft_task extra=(--motion-monitor);;
    S025) signal=aircue mode=live task=air_task extra=(--motion-monitor);;
    S026) signal=airother mode=live task=air_task extra=(--motion-monitor);;
    S014) signal=cue mode=live task=draft_task;;
    S015) signal=other mode=live task=draft_task;;
    S016) signal=late mode=live task=draft_task;;
    S017) signal=late mode=serial task=draft_task;;
    S018) signal=other mode=serial task=draft_task;;
    S019) signal=cue mode=serial task=draft_task;;
    S003) signal=cue mode=live;;
    S004) signal=cue mode=serial;;
    S005) signal=other mode=serial;;
    S006) signal=other mode=live;;
    S007) signal=late mode=live;;
    S008) signal=late mode=serial;;
    *) exit 2;;
esac
test "$(git rev-parse HEAD)" = "$2"
git diff --quiet HEAD -- '*.py' rua_r05/protocol rua_r06
test ! -e runs/g-attempt-R06${id}
test ! -e r03c_data/R06${id}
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
mkdir runs/r06-jobs/R06${id}
(set -C; : > runs/r06-memory/${id}.jsonl)
exec "$p" -u -m rua_r06 panda -- "${extra[@]}" --signal "$signal" --review-mode "$mode" --id "R06${id}" --scene R05W  --task-file "$PWD/rua_r06/$task.txt"  --plan-images --duplex --memory-file "$PWD/runs/r06-memory/${id}.jsonl"  --task-boundaries --point-sheet --world-delta --goal-header --asset-sources --rejected-geometry --prior-depth --dispatch-scope --directed-empty --pose-axes --compare-rolls --release-scope > runs/r06-jobs/R06${id}/log 2>&1
