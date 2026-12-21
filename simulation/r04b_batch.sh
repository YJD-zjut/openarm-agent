#!/bin/bash
# Sequential isolated jobs; no replay, no retry, no recovery from unknown state.
set -eu
cd "$(dirname "$0")"
P=../../../v10/benchmark/bin/python
export PYTHONPATH=../src:../integrations/codex_openarm_mcp/src:../deploy/monitor:.
base=$(git rev-parse HEAD)
wait_job(){
  while systemctl --user is-active --quiet "evorua-$1"; do sleep 2; done
  grep -q 'exit=0' "runs/g2-jobs/$1/exit"
}
wait_job R04B201
for tag in R04S201 R04S202 R04S203 R04S204; do
  test "$(git rev-parse HEAD)" = "$base"
  git diff --quiet HEAD -- '*.py' '*.sh'
  bash r03g2_job.sh "$tag" r04b_free.py "$tag"
  wait_job "$tag"
  "$P" r03g2_store.py "$tag"
  "$P" -c 'from r03f_evidence import events;import sys
e=events(sys.argv[1])[-1]
print(e)
if e["kind"]!="end" or e["unknown"] or e["locked"]:raise SystemExit(3)' "$tag"
done
