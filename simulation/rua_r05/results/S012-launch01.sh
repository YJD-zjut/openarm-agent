#!/bin/bash
set -eu
test "$(git rev-parse HEAD)" = "$(git rev-parse 25d4b91a)"
git diff --quiet HEAD -- '*.py' 'rua_r05/protocol'
test ! -d /proc/2591992
test ! -e runs/g-attempt-R05S012
test ! -e runs/r05-memory/S012.jsonl
mkdir runs/r05-jobs/R05S012
(set -C; : > runs/r05-memory/S012.jsonl)
exec /home/yjd/openarm_agent/sim_ws/v10/benchmark/bin/python -u -m rua_r05 panda -- --id R05S012 --scene R04F --task-file "$PWD/rua_r05/protocol/R05S005.txt" --followup-task-file "$PWD/rua_r05/protocol/R05S005-followup.txt" --duplex --memory-file "$PWD/runs/r05-memory/S012.jsonl" --point-sheet > runs/r05-jobs/R05S012/log 2>&1
