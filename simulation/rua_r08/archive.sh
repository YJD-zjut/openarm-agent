#!/bin/bash
set -euo pipefail
P=$1
caseid=$2
[[ $caseid =~ ^S[0-9]+$ ]]
id=R08$caseid
job=runs/r08-jobs/$id
if systemctl --user is-active -q evorua-$id; then exit 1;fi
root=runs/$(basename "$(head -1 "$job/log")")
o=rua_r08/results/$id
unknown=$("$P" - "$root" <<'PY'
import json,sys,pathlib
e=json.loads(next(pathlib.Path(sys.argv[1]).glob('?'*32+'.jsonl')).read_bytes().splitlines()[-1])
assert e['kind']=='end'
print(int(e['unknown']))
PY
)
mkdir -p "$o"
checks=(rua_r06.session_cost rua_r07c.history_audit)
case "$caseid" in S006|S007|S008|S009|S010) checks+=(rua_r08.verify_projection);; esac
if [[ $unknown == 0 ]];then
  checks+=(rua_r06.latest_review)
  case "$caseid" in
    S004|S005|S011|S012|S013|S014|S015|S017) checks+=(rua_r08.goals);;
    *) checks+=(rua_r08.check rua_r07c.physical rua_r07b.measure);;
  esac
fi
if [[ $caseid == S010 ]];then checks+=(rua_r08.coverage_review);fi
for k in "${checks[@]}";do "$P" -m "$k" "$root" >"$o/${k#*.}.json";done
"$P" -m rua_r08.replay "$root" >"$o/replay.json"
"$P" rua_r07b/pack.py "$root" "$o" "runs/g-attempt-$id" "$job/log" "$job/gpu.csv" "runs/r08-memory/${caseid}.jsonl"
(cd runs;sha256sum --quiet -c ../"$o/originals.sha256")
