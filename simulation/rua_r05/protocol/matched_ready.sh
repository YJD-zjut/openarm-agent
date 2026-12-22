#!/bin/bash
set -eu
p=$1
head=$2
test -s r01_first_xml.sha256
git diff --quiet HEAD -- r01_first_xml.sha256
for n in 042 043 044 045 046 047 048 049; do
  test "$(git rev-parse HEAD)" = "$head"
  git diff --quiet HEAD
  tag=R05D$n
  echo "Starting $tag $(date -Is)"
  log=runs/r05-jobs/$tag.log
  (set -C; exec "$p" -u -m rua_r05 panda-watch "$tag" >"$log" 2>&1)
  "$p" - "$log" <<'PY'
from pathlib import Path
import sys,json
from rua_r05.closure_status import inspect
d=Path(Path(sys.argv[1]).read_text().splitlines()[0])
f,=d.glob('?'*32+'.jsonl')
events=list(map(json.loads,f.read_bytes().splitlines()))
end=inspect(events)
if not end['closed'] or end['pending_native_calls'] or end['locked'] or end['unknown']:
    raise RuntimeError(end)
for r in events:
    if r['kind']=='receipt':
        x=r['result']
        if x['status'] not in ('motion_completed','read') and not (
                x['status']=='partial' and x.get('reason')=='visual_revocation'):
            raise RuntimeError((r['id'],x['status'],x.get('reason')))
print('ledger closed', d.name)
PY
done
