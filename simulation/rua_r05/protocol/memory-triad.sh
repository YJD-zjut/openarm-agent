#!/bin/bash
set -eu
py=$1
ref=10ba27845d109271fb73a0140383adeb33bf0019
for n in 006 007 008; do
  tag=R05S$n
  mkdir "runs/r05-jobs/$tag"
  mem="$PWD/runs/r05-memory/S$n.jsonl"
  git diff --exit-code "$ref" -- '*.py' 'rua_r05/protocol/*.txt' 'rua_r05/protocol/README.md' 'rua_r05/results/S006-008-start.json' ':(exclude)rua_r05/recovery_audit.py'
  "$py" - "$mem" <<'PY'
import hashlib,pathlib,json,sys
p=pathlib.Path(sys.argv[1])
digest=hashlib.sha256(p.read_bytes()).hexdigest()
if digest!=json.loads(pathlib.Path('rua_r05/results/S006-008-start.json' ':(exclude)rua_r05/recovery_audit.py').read_text())[p.name]['sha256']:
    raise ValueError('journal mismatch')
print(p.name,digest,flush=True)
PY
  "$py" -u -m rua_r05 panda -- --id "$tag" --scene R04E --task-file "$PWD/rua_r05/protocol/R05S001.txt" --memory-file "$mem" >"runs/r05-jobs/$tag/log" 2>&1
  echo "returned $tag" 
done
