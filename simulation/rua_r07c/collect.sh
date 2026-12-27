#!/bin/bash
set -eu
id=$1
out=rua_r07c/results/$id
mkdir -p "$out"
log=runs/r07-jobs/$id/log
root=$(head -1 "$log");root=runs/${root##*/}
test -s "$root/actual.xml"
"$P" -m rua_r06.session_cost "$root" >"$out/session_cost.json"
"$P" -m rua_r07c.history_audit "$root" >"$out/history.json"
if ! grep -q '"unknown": true' "$out/session_cost.json";then
 "$P" -m rua_r07c.physical "$root" >"$out/physical.json"
 "$P" -m rua_r06.latest_review "$root" >"$out/handoff.json"
 "$P" -m rua_r07b.measure "$root" >"$out/measure.json"
 "$P" -m rua_r06.air_window "$root" >"$out/air_window.json"
fi
if [[ ! -e "$out/subset.tar.xz" ]];then
 "$P" rua_r07b/pack.py "$root" "$out" "runs/g-attempt-$id" "$log" "runs/r07-memory/${id#R07}.jsonl"
fi
(cd runs;sha256sum --quiet -c ../"$out/originals.sha256")
(cd "$out";sha256sum -c subset.sha256)
