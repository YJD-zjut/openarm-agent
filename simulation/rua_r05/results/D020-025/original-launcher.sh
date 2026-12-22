#!/bin/bash
set -eu
p=/home/yjd/openarm_agent/sim_ws/v10/benchmark/bin/python
for n in 020 021 022 023 024 025; do
 test "$(git rev-parse HEAD)" = e24551c6afb13a2f45bca6ad7f34c20e08e263c6
 git diff --quiet HEAD -- '*.py' 'rua_r05/protocol'
 echo "start R05D$n $(date -Is)"
 "$p" -u -m rua_r05.signal_trial "R05D$n" > "runs/r05-jobs/R05D$n.log" 2>&1
 "$p" - "runs/r05-jobs/R05D$n.log" <<'PY'
import pathlib,json,sys
r=pathlib.Path(next(x for x in pathlib.Path(sys.argv[1]).read_text().splitlines()if x.startswith('/home/')))
p,=r.glob('?'*32+'.jsonl');e=[json.loads(x)for x in p.read_bytes().splitlines()]
assert e[-1]['kind']=='end'and not e[-1]['locked']and not e[-1]['unknown'],e[-1]
print('original closed',r,flush=True)
PY
done
"$p" -m rua_r05.signal_results "$PWD" fast-v2 > runs/r05-jobs/D020-025-summary.json
