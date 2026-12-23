"""Controlled motion and review scheduling only; unrestricted native successor."""
from pathlib import Path
import json
import subprocess
import sys
from hashlib import sha256

from r03f_open import trial
from rua_r05.yaw_witness import Body, pins, config, check, one, DuplexSession
from rua_r05.world_delta import WorldDeltaMixin


class Session(WorldDeltaMixin, DuplexSession):
    pass


def main(root):
    pins()
    trace = Path('evaluation/trace.jsonl')
    expected = json.loads(Path('rua_r05/results/D092/static.json').read_bytes())['hashes']
    for name,digest in expected.items():
        check(sha256((root/name).read_bytes()).hexdigest()==digest, name)
    events = list(map(json.loads,one(root.glob('?'*32+'.jsonl')).read_bytes().splitlines()))
    args = one(e['result']['args'] for e in events if e['kind']=='receipt'
               and e['result'].get('ref')=='p1' and 'prediction' in e['result'])
    task = Path('rua_r05/protocol/R05S016.txt').read_text().strip()
    tag='R05D097'
    with Path('runs/g-attempt-'+tag).open('x') as f:
        json.dump(dict(source=root.name,tag=tag,task=task,role='controlled prefix',
                       code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()),f)
    b=Body(config('R04G',paced=True))
    try:
        s=Session(b,'conditional')
        try:
            original=s.source
            s.source='deterministic'
            s.event('r05_config',tag=tag,scene='R04G',task=task,source='controlled prefix')
            s.actor('obs','observe',{})
            p=s.actor('pre','preview_move',args)
            check(p['status']=='read','preview')
            q='What visible objects, if any, could obstruct the hand near the yellow rectangular box? Briefly report observations and uncertainty.'
            s.actor('ask','schedule_review',dict(question=q))
            r=s.actor('hover','execute_plan',dict(ref=p['ref']))
            check(r['status']=='motion_completed' and not s.unknown and not s.current()['locked'],'prefix')
            check(s.current()['steps']==47 and (b.run/trace).read_bytes().splitlines()==
                  (root/trace).read_bytes().splitlines()[:47],'prefix trace')
            s.event('matched_trace',steps=47)
            s.capture()
            s.source=original
            s.goal_header=True
            s.point_sheet=True
            s.asset_sources=True
            s.memory_path=Path('runs/r05-memory/D097.jsonl')
            s.memory_path.touch(exist_ok=False)
            s.active_task=task
            s.active_task_event=s.event('current_user_task',task=task,source='actual user task file')
            trial(s,task+' A background visual review from the preceding approach is available to query. It may be pending or historical.',s.deadline)
        finally:
            s.close()
    finally:
        b.close()


if __name__=='__main__':
    main(Path(sys.argv[1]))
