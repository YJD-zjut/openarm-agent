#!/bin/bash
# Launch from a21/simulation after collection. Fail closed on divergent prefixes.
set -eu
for k in "$@";do
 for m in QA QB;do
  [[ -s ../$k$m.audit ]] && continue
  if [[ $m == QB ]];then
   python3 - "$k" <<'PY'
import json,sys,pathlib
r=pathlib.Path('runs')
p=json.loads((r/'QA18f'/sys.argv[1]/'run.json').read_text())['run']
(r/'QB18f'/sys.argv[1]/'fork.json').write_text(json.dumps(dict(parent=p,step=10,source='independent autonomous roll-out, matching reset only')))
PY
  fi
  bash ../../v18j/bench audit19d.py "$m/$k" > ../$k$m.tmp
  grep -q '^MROW ' ../$k$m.tmp
  mv ../$k$m.tmp ../$k$m.audit
 done
 bash fork20.sh "$k"
 rank=$(cd .. && python3 -B simulation/cross21.py "$k")
 if [[ -n "$rank" && ! -s ../YZ$k.audit ]];then
  source ../../v18i/env
  export LIBERO_CONFIG_PATH=$(realpath ../../v10/lcfg)
  ../../env/bin/python -B branch20a2.py "$k" "$rank" QB
  bash ../../v18j/bench audit19d.py "YZ/$k" >../YZ$k.audit
 fi
done
