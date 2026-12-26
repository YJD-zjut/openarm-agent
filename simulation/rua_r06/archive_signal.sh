#!/bin/bash
# Post-exit only. No controller or model calls.
set -euo pipefail
id=$1
p=$2
[[ $id =~ ^R06S0(0[3-8]|1[4-9]|2[5-9]|3[0-3])$ ]]
for suffix in '' -feed; do
  while systemctl --user is-active --quiet "evorua-$id$suffix"; do sleep 2; done
done
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
log="runs/r06-jobs/$id/log"
root=$(head -1 "$log")
[[ $root == "$PWD"/runs/* && ${root##*/} =~ ^[a-f0-9]{32}$ ]]
root=runs/${root##*/}
o=rua_r06/results/$id
mkdir -p rua_r06/results
mkdir "$o"
"$p" -m rua_r06.pack "$root" "$o" "runs/$id-shadow.jsonl" "runs/g-attempt-$id" "$log" "runs/r06-memory/${id#R06}.jsonl"
if [ -d "$root/r06-opinion" ];then
  cp -r "$root/r06-opinion" "$o/"
  if [ -s "$root/r06-opinion/candidate-1.json" ];then
    step=$("$p" -c 'import json,sys;print(int(json.load(open(sys.argv[1]))["source"]["step"]))' "$root/r06-opinion/candidate-1.json")
    cp "$root/r05-frame-$step.npz" "$o/"
  fi
fi
if [[ "$id" == R06S03[23] && -s "$root/r06-opinion/feed.jsonl" ]];then
  "$p" -c 'import json,sys,shutil,pathlib; r=pathlib.Path(sys.argv[1]); [shutil.copyfile(r/f, pathlib.Path(sys.argv[2])/f) for f in { "r05-frame-%d.npz"%json.loads(line)["source"]["step"] for line in (r/"r06-opinion/feed.jsonl").read_text().splitlines() if json.loads(line)["kind"]=="queued"}]' "$root" "$o"
fi
if [[ "$id" == R06S031 ]]; then
  "$p" -m rua_r06.paired_windows "$root" > "$o/paired.json"
  exit 0
fi
"$p" -m rua_r06.score_signal "$root" > "$o/score.json"
