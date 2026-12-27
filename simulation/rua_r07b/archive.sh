set -euo pipefail
id=$1
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor OPENARM_SIM_ROOT=$(realpath ../../..);
log=runs/r07-jobs/$id/log
root=$(head -1 "$log");root=runs/${root##*/}
o=rua_r07b/results/$id
mkdir -p "$o"
"$P" -m rua_r07.analyze "$root" "$o"
"$P" -m rua_r07.timeline "$root" > "$o/timeline.json"
"$P" -m rua_r07.receipts "$root" > "$o/receipts.json"
"$P" -m rua_r07b.measure "$root" >"$o/measure.json"
if [[ ! -e "$o/subset.tar.xz" ]];then
"$P" rua_r07b/pack.py "$root" "$o" "runs/g-attempt-$id" "$log" "runs/r07-memory/${id#R07}.jsonl"
fi
(cd runs;sha256sum --quiet -c ../"$o/originals.sha256")
(cd "$o";sha256sum -c subset.sha256)
