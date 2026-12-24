#!/bin/bash
# Manual invocation after the physical writer and passive channel have exited.
set -eu
p=$1
root=$2
id=$3
shadow=$4
out=rua_r06/results/$id
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
export OPENARM_SIM_ROOT=$(realpath ../../..)
mkdir -p "$out"
"$p" -m rua_r06.reconcile "$root" "$shadow" >"$out/audit.json"
"$p" -m rua_r06.summarize "$out/audit.json" >"$out/summary.json"
"$p" -m rua_r06.feedback "$root" >"$out/feedback.json"
"$p" -m rua_r06.progress "$root" >"$out/jaws.json"
"$p" -m rua_r06.check_episodes "$root" >"$out/history.json"
"$p" -m rua_r06.pack "$root" "$out" runs/"$id"-shadow*.jsonl "runs/g-attempt-$id" "runs/r06-jobs/$id/log" "runs/r06-memory/${id#R06}.jsonl"
