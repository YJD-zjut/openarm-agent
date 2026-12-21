#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
test -z "$(git status --porcelain)"
id=$1
[[ $id =~ ^R04M-RB11[A-Z]?$ ]]
j=$HOME/evorua-sim-runtime/R04M-jobs
d=$j/$id
mkdir "$d"
cp rua_r04b/{probe.sh,native_tiles.py} "$j"/R04M-SVC13G2/*.py "$d/"
echo "$(date -Ins) $(git rev-parse HEAD) gpu2 detached tmux bash probe.sh RA04G1:0,1,2 RA06G1:0 RA04G1:0" >"$d/request"
cd "$d"
python3 - <<'PY'
import json,uuid,pathlib
with open('input.jsonl','x') as f:
    for task,i in [('04',0),('04',1),('04',2),('06',0),('04',0)]:
        w=json.loads(pathlib.Path(f'../R04M-RA{task}G1/{i}.wire').read_bytes())
        assert not w['tools'] and 'client_request_id' not in w
        print(json.dumps(dict(w,client_request_id=uuid.uuid4().hex)),file=f)
PY
sha256sum *.py probe.sh input.jsonl >hashes
remote=/data/vla/YJD_rua/experiments-lite/$id
opts=(-T -o RemoteCommand=none -o BatchMode=yes)
ssh "${opts[@]}" evorua "umask 077; mkdir '$remote'"
rsync -a -e 'ssh -T -o RemoteCommand=none -o BatchMode=yes' *.py probe.sh input.jsonl hashes request "evorua:$remote/"
ssh "${opts[@]}" evorua "tmux -L rua04m new-session -d -s $id 'bash $remote/probe.sh'"
