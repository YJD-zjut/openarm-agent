#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source ./isolate.sh
[[ ${CUDA_VISIBLE_DEVICES:-} == 3 ]]
run(){
 local f
 f=$(mktemp "$P/results/A3-command-XXXXXXXX")
 bash a3.sh "$@" | tee "$f" >&2 || return 1
 grep -E "^$P/results/A3-$1-[a-zA-Z0-9]{8}$" "$f"
}
C=$(run collect)
B=$(run base)
dirs=("$C" "$B")
for arm in local success;do
 if python3 -IB - "$C" "$arm" <<'PY'
import json,sys
a=json.load(open(sys.argv[1]+'/labels.json'))
def pool(local):
 return [x['key'] for x in a if x['eligible'] and (local or x['strict'])]
keys=pool(sys.argv[2]=='local')
if len({int(k[1:])//2 for k in keys})<2 or (sys.argv[2]=='success' and keys==pool(True)):
 print('SKIP insufficient or identical pool',sys.argv[2],keys)
 sys.exit(3)
PY
 then
  r=$(run "$arm" "$C")
  dirs+=("$r")
 else
  rc=$?; [[ $rc == 3 ]] || exit "$rc"
 fi
done
python3 -B a3score.py "${dirs[@]}" | tee "$C-summary.txt"
