"""Developer matched S83 prefix, original descent target, segmented OSC."""
import json,sys
from pathlib import Path
from r03g_probe import control
from r03g_ledger import audit
from r03f_evidence import events
from r04_workspace import Workspace
from r03g_delegate import absolute


def run(s,tag):
    assert tag=='R04S92'
    source=Path(audit('R04S83',True)['run'])
    seg=list(map(json.loads,(source/'control/audit.jsonl').read_bytes().splitlines()))[1]
    s.source='replay'
    first=s.actor('prefix','move',absolute(seg['cmd']))
    assert first['status']=='motion_completed'
    target_steps=seg['end']
    assert s.current()['steps']==target_steps
    old=(source/'evaluation/trace.jsonl').read_bytes().splitlines()[:target_steps]
    new=(s.arm.run/'evaluation/trace.jsonl').read_bytes().splitlines()
    assert old==new,'prefix must match'
    s.source='deterministic'
    assert s.actor('view','observe',{})['status']=='read'
    plan=next(e['record'] for e in events('R04S83') if e['kind']=='workspace_plan' and e['record']['ref']=='p2')
    p=s.actor('preview','preview_move',plan['args'])
    assert p['status']=='read' and p['prediction']['target']==plan['prediction']['target']
    r=s.actor('segmented','follow_plan',dict(ref=p['ref'],segments=3))
    print('segmented',r['status'],r.get('output'),s.current()['steps'],flush=True)


if __name__=='__main__':control(sys.argv[1],run,Workspace,scene='R04B')
