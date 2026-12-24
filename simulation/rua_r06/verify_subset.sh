#!/bin/bash
set -eu
out=$1
root=$2
shadow=$3
p=$4
(cd "$out";sha256sum -c subset.sha256)
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
set -o pipefail
"$p" -m rua_r06.reconcile "$root" "$shadow" "$out/originals.sha256" | cmp - "$out/audit.json"
"$p" -m rua_r06.summarize "$out/audit.json" | cmp - "$out/summary.json"
for pair in feedback:feedback progress:jaws check_episodes:history; do
    "$p" -m "rua_r06.${pair%:*}" "$root" | cmp - "$out/${pair#*:}.json"
done
