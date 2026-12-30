#!/bin/bash
set -euo pipefail
p=$1
rev=$2
case "$3" in
  S225|S221|S222|S223|S224|S210|S211|S209|S208|S207|S206|S205R|S205|S204) scene=R07W;;
  *) exit 2;;
esac
id=R07$3
test "$(git rev-parse HEAD)" = "$rev"
if [ "${4-}" != worker ]; then
  for name in "g-attempt-$id" "r07-jobs/$id" "$id-launch.log";do test ! -e runs/"$name";done
  systemd-run --user --unit="evorua-$id" --working-directory="$PWD" -p StandardOutput=file:"$PWD/runs/$id-launch.log" -p StandardError=inherit /bin/bash -x rua_r07c/history.sh "$p" "$rev" "$3" worker
  exit
fi
id=$3
mode=latest-live
signal=airflash
task=history_task
if [[ $id == S206* ]]; then task=history_task2; fi
if [[ $id == S208 ]]; then task=history_task3; fi
case "$id" in S209|S210|S211) task=history_task3;; esac
case "$id" in S210|S211) mode=latest-serial;; esac
if [[ $id == S210 ]]; then signal=steady; fi
extra=(--motion-monitor)
extra+=(--pad-relations)
extra+=(--visible-region)
if [[ $id == S210 || $id == S211 || $id == S209 || $id == S208 || $id == S206 || $id == S205R ]];then extra+=(--history-gallery);fi
case "$id" in
 S225|S221|S222|S223|S224) task=history_task3;extra+=(--history-gallery --history-provenance);;
esac
if [[ $id == S225 ]]; then extra+=(--history-read-join);fi
case "$id" in S222|S223) extra+=(--window-pair);; esac
case "$id" in S223|S224) signal=steady;; esac
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
test "$(git rev-parse HEAD)" = "$2"
git diff --quiet HEAD -- '*.py' rua_r05/protocol rua_r06 rua_r07 rua_r07b rua_r07c
test ! -e runs/g-attempt-R07${id}
test ! -e r03c_data/R07${id}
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
mkdir -p runs/r07-memory runs/r07-jobs
mkdir runs/r07-jobs/R07${id}
(set -C; : > runs/r07-memory/${id}.jsonl)
exec "$p" -u -m rua_r06 panda -- "${extra[@]}" --signal "$signal" --review-mode "$mode" --id "R07${id}" --scene "$scene"  --task-file "$PWD/rua_r07c/$task.txt"  --plan-images --duplex --memory-file "$PWD/runs/r07-memory/${id}.jsonl"  --task-boundaries --point-sheet --world-delta --goal-header --asset-sources --rejected-geometry --prior-depth --dispatch-scope --directed-empty --pose-axes --compare-rolls --release-scope > runs/r07-jobs/R07${id}/log 2>&1
