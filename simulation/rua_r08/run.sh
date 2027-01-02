#!/bin/bash
set -euo pipefail
p=$1
rev=$2
cell_runtime=
network=()
case "$3" in
 SF253|SF261|SF266|SF268|SF270|SF286|SF295|SF300) cell_runtime=live ;;
 SF254) cell_runtime=sealed ;;
esac
if [[ -n "$cell_runtime" ]]; then
  umask 077
  network=(-p IPAddressDeny=any -p IPAddressAllow=localhost -p LimitCORE=0)
  test ! -e "runs/r08-memory/$3.jsonl"
  test ! -e "r03c_data/R08$3"
fi
case "$3" in S001|S002|S003|S006|S007|S008|S009|S010|SF008|SF009) scene=R07W;; S004) scene=R08X;; S005|SF093) scene=R08Y;; S011|S012|S013|S014|S015|S017|SF002|SF014|SF024|SF034|SF061|SF063|SF068|SF071|SF072|SF077|SF078|SF087|SF094|SF253|SF254|SF261|SF266|SF268|SF270|SF286|SF295|SF300) scene=R08Z;; *) exit 2;; esac
id=R08$3
if [[ $3 == SF* ]];then export EVORUA_R08F_LOADS=by-slot;fi
test "$(git rev-parse HEAD)" = "$rev"
if [ "${4-}" != worker ]; then
  for name in "g-attempt-$id" "r08-jobs/$id" "$id-launch.log";do test ! -e runs/"$name";done
  systemd-run --user "${network[@]}" --unit="evorua-$id" --working-directory="$PWD" -p StandardOutput=file:"$PWD/runs/$id-launch.log" -p StandardError=inherit /bin/bash -x rua_r08/run.sh "$p" "$rev" "$3" worker
  exit
fi
id=$3
mode=latest-live
signal=steady
task=relocate
extra=(--motion-monitor --pad-relations --visible-region --history-gallery --history-provenance --history-read-join)
case "$id" in
 SF008|SF009)
    mode=latest-during
    task=../rua_r07c/history_task3
    extra+=(--project-opinion --window-pair --stream-workspace)
    if [[ $id == SF008 ]];then signal=airflash;fi;;
 S006|S007|S008|S009|S010)
    task=../rua_r07c/history_task3
    extra=(--motion-monitor --pad-relations --visible-region --history-gallery --history-provenance)
    if [[ $id != S009 ]];then extra+=(--retain-grid);fi
    if [[ $id != S007 ]];then signal=airflash;fi
    if [[ $id == S010 ]];then extra+=(--grid-coverage);fi
    if [[ $id == S008 || $id == S010 ]];then mode=latest-serial;fi;;
esac
if [[ $id == S002 ]]; then extra+=(--describe-continuation);fi
if [[ $id == S003 ]]; then extra+=(--plan-relations);fi
if [[ $id == S004 ]];then task=cube;extra+=(--followup-task-file "$PWD/rua_r08/relative.txt");fi
case "$id" in S005|S011|S012|S013|S014|S015|S017|SF002|SF014|SF024|SF034|SF061|SF072|SF077|SF078|SF087|SF093) extra+=(--followup-task-file "$PWD/rua_r08m/next.txt");;esac
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
exec 9>>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
test "$(git rev-parse HEAD)" = "$2"
git diff --quiet HEAD -- '*.py' rua_r05/protocol rua_r06 rua_r07 rua_r07b rua_r07c rua_r08 rua_r08f
test ! -e runs/g-attempt-R08${id}
test ! -e r03c_data/R08${id}
test -s r01_first_xml.sha256
"$p" - "$scene" <<'PY'
from r03f_open import pins,config
from r03b_keep import effects
from hashlib import sha256
import r03e_boxes
import sys
pins();config(sys.argv[1],paced=True)
print('Optional fixture closure records:',len(effects()))
for f,h in r03e_boxes.PINS.items():
    if sha256((r03e_boxes.ROOT/f).read_bytes()).hexdigest()!=h:raise ValueError(f)
PY
mkdir -p runs/r08-memory runs/r08-jobs
job=runs/r08-jobs/R08${id}
mkdir "$job"
if [[ -n "$cell_runtime" ]]; then
  printf '%s\n' "$rev" > "$job/code"
  printf '%s\n' "$INVOCATION_ID" > "$job/invocation"
  date -Ins > "$job/start"
  finish() {
    local rc=$?
    if [[ -n "${gpu-}" ]];then kill "$gpu" 2>/dev/null || true;fi
    echo "$rc" > "$job/exit"
    date -Ins > "$job/end"
  }
  trap finish EXIT
fi
if [[ $id == S013 || $id == S014 || $id == S015 || $id == S017 ]];then extra+=(--plan-relations);fi
if [[ $id == S015 || $id == S017 ]];then extra+=(--describe-descent);fi
if [[ $id == S017 ]];then extra+=(--palm-sources);fi
if [[ $id == SF014 || $id == SF002 ]];then
  mode=latest-during
  extra+=(--palm-sources --plan-relations --describe-descent)
fi
module=rua_r06
if [[ -n "$cell_runtime" ]]; then
  module=rua_r08f
  extra+=(--followup-task-file "$PWD/rua_r08m/next.txt" --plan-relations --describe-descent
          --stream-workspace --cell-value --reuse-spans --osc-sweep --measured-pads --past-action
          --cell-runtime "$cell_runtime")
  if [[ $id == SF261 ]]; then extra+=(--carry-notebook); fi
  if [[ $id == SF266 || $id == SF268 || $id == SF270 || $id == SF286 || $id == SF295 || $id == SF300 ]]; then extra+=(--carry-notebook --window-notebook); fi
  if [[ $id == SF270 || $id == SF286 || $id == SF295 || $id == SF300 ]]; then extra+=(--notebook-display); fi
  if [[ $id == SF286 || $id == SF295 || $id == SF300 ]]; then extra+=(--full-lower); fi
  if [[ $id == SF295 || $id == SF300 ]]; then extra+=(--pad-depth); fi
  if [[ $id == SF300 ]]; then extra+=(--ora-ramp); fi
fi
if [[ $id == SF087 || $id == SF093 || $id == SF094 || $id == SF077 || $id == SF078 || $id == SF072 || $id == SF071 || $id == SF068 || $id == SF063 || $id == SF061 || $id == SF024 || $id == SF034 ]];then
  module=rua_r08f
  extra+=(--plan-relations --describe-descent --stream-workspace)
fi
if [[ $id == SF014 ]];then
  module=rua_r08f
  extra+=(--concise-contract --stream-workspace --project-opinion)
fi
if [[ $id == S013 ]];then extra+=(--report-spans);fi
if [[ $id == SF094 || $id == SF071 || $id == SF068 || $id == SF063 ]];then
  task=../rua_r08f/code_relocate
  extra+=(--followup-task-file "$PWD/rua_r08f/code_next.txt" --reuse-spans)
fi
if [[ $id == SF068 || $id == SF071 ]];then extra+=(--cell-value);fi
if [[ $id == SF071 ]];then extra+=(--osc-sweep);fi
if [[ $id == SF094 ]];then extra+=(--cell-value --osc-sweep);fi
if [[ $id == SF087 || $id == SF093 || $id == SF077 || $id == SF078 || $id == SF072 ]];then extra+=(--reuse-spans --cell-value --osc-sweep);fi
if [[ $id == SF078 || $id == SF087 || $id == SF093 || $id == SF094 ]];then extra+=(--measured-pads);fi
if [[ $id == SF087 || $id == SF093 || $id == SF094 ]];then extra+=(--past-action);fi
if [[ $id == SF061 ]];then extra+=(--program-mode --reuse-spans);fi
if [[ $id == SF034 ]];then extra+=(--workspace-offer --reuse-spans);fi
if [[ $id == SF087 || $id == SF093 || $id == SF094 || $id == SF077 || $id == SF078 || $id == SF072 || $id == SF071 || $id == SF068 || $id == SF063 || $id == SF061 || $id == SF024 || $id == SF034 || $id == SF014 || $id == SF002 || $id == S012 || $id == S013 || $id == S014 || $id == S015 || $id == S017 || -n "$cell_runtime" ]]; then
  "$p" -m rua_r06.release_memory "runs/r08-memory/${id}.jsonl"
  extra+=(--memory-index)
else
  (set -C; : > runs/r08-memory/${id}.jsonl)
fi
nvidia-smi --query-gpu=timestamp,memory.used,memory.free,utilization.gpu --format=csv -l 1 9>&- > runs/r08-jobs/R08${id}/gpu.csv &
gpu=$!
if [[ -z "$cell_runtime" ]];then trap 'kill "$gpu" 2>/dev/null || true' EXIT;fi
"$p" -u -m "$module" panda -- "${extra[@]}" --signal "$signal" --review-mode "$mode" --id "R08${id}" --scene "$scene"  --task-file "$PWD/rua_r08/$task.txt"  --plan-images --duplex --memory-file "$PWD/runs/r08-memory/${id}.jsonl"  --task-boundaries --point-sheet --world-delta --goal-header --asset-sources --rejected-geometry --prior-depth --dispatch-scope --directed-empty --pose-axes --compare-rolls --release-scope > runs/r08-jobs/R08${id}/log 2>&1
