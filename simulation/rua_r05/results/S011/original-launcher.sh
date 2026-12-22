#!/bin/bash
set -eu
for n in 011 012; do
 test "$(git rev-parse HEAD)" = "$(git rev-parse 25d4b91a)"
 git diff --quiet HEAD -- '*.py' 'rua_r05/protocol'
 tag=R05S$n
 mkdir "runs/r05-jobs/$tag"
 mem="$PWD/runs/r05-memory/S$n.jsonl"
 (set -C; : >"$mem")
 args=()
 if [[ "$n" = 012 ]]; then args+=(--point-sheet); fi
 echo "start $tag"
 "$1" -u -m rua_r05 panda -- --id "$tag" --scene R04F --task-file "$PWD/rua_r05/protocol/R05S005.txt" --followup-task-file "$PWD/rua_r05/protocol/R05S005-followup.txt" --duplex --memory-file "$mem" "${args[@]}" >"runs/r05-jobs/$tag/log" 2>&1
 "$1" - "runs/r05-jobs/$tag/log" <<'PY'
import sys,pathlib,json
p=pathlib.Path(next(x for x in pathlib.Path(sys.argv[1]).read_text().splitlines()if x.startswith('/home/')))
f,=p.glob('?'*32+'.jsonl');end=json.loads(f.read_text().splitlines()[-1])
print(p,end)
if end['kind']!='end' or end['unknown'] or end['locked']:raise RuntimeError('unresolved trial')
PY
done
