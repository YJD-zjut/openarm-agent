# Post-hoc census: complete missing ranks for each None preview, no actor or adaptation.
set -eu
sed "s/mode='YZ' if cross/mode='Z'+str(rank) if cross/" branch20a2.py > replay22.py
source ../../v18i/env
export LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg)
for k in P31 J32 P33 J34 P35 J36;do
 for rank in 0 1 2;do
  mode=Z$rank
  if python3 - "$k" "$rank" <<'PY'
import json,sys
r=next(x for x in map(json.loads,open('../../a21/release/scores.jsonl')) if x['key']==sys.argv[1])
assert r['none']['first']['count']==3
raise SystemExit(int(sys.argv[2]) in {r[m]['first']['rank'] for m in ('low','none')})
PY
  then
   ../../env/bin/python -B replay22.py "$k" "$rank" QB
   bash ../../v18j/bench audit19d.py "$mode/$k" > "../$mode$k.audit"
  fi
 done
done
