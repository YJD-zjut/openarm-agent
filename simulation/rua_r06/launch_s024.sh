#!/usr/bin/env bash
# Standalone local Panda. Invocation from simulation/, with benchmark Python as $1.
set -euo pipefail
test "$(git rev-parse HEAD)" = "$2"
test -z "$(git status --porcelain)"
test ! -e runs/g-attempt-R06S024
test ! -e runs/r06-memory/S024.jsonl
# The original is read-only to this procedure. A new session gets its own copy.
(cd runs && grep '  r06-memory/S023.jsonl$' ../rua_r06/results/R06S023/originals.sha256 | sha256sum -c -)
( set -C; cat runs/r06-memory/S023.jsonl >runs/r06-memory/S024.jsonl )
exec "$1" -u -m rua_r06 panda -- --memory-index --motion-monitor --id R06S024 --scene R05W \
 --task-file "$PWD/rua_r05/protocol/R05S005.txt" --followup-task-file "$PWD/rua_r05/protocol/R05S003.txt" \
 --plan-images --duplex --memory-file "$PWD/runs/r06-memory/S024.jsonl" \
 --task-boundaries --point-sheet --world-delta --goal-header --asset-sources --rejected-geometry \
 --prior-depth --dispatch-scope --directed-empty --pose-axes --compare-rolls --release-scope
