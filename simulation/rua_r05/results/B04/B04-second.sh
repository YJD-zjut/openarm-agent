set -eu
exec 9>../../r02-int/simulation/runs/g2-jobs/writer.lock
flock -n 9
export MUJOCO_GL=egl PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:..:rua_g2:../src:../integrations/codex_openarm_mcp/src:../deploy/monitor
p=/home/yjd/openarm_agent/sim_ws/v10/benchmark/bin/python
for i in 174 175 176 177;do
 test "$(git rev-parse --short=8 HEAD)" = 7af09efe
 log=runs/r05-jobs/R05B$i.log
 (set -C; "$p" -u -m rua_r05 panda-signal R05B$i >"$log" 2>&1)
 "$p" - "$log" <<'PY'
from pathlib import Path
import sys,json
from rua_r05.closure_status import inspect
p=Path(Path(sys.argv[1]).read_text().splitlines()[0])
events=list(map(json.loads,next(p.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
r=inspect(events)
assert r['closed'] and not (r['locked'] or r['unknown'] or r['pending_native_calls']),r
assert all(e['result']['status'] in ('motion_completed','read') for e in events if e['kind']=='receipt')
print(sys.argv[1],p)
PY
done
