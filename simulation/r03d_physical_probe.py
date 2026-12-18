"""Isolated developer branches. A preview is never model authorization to execute."""
import json,sys
from pathlib import Path
from r03d_place import Place,Body,pins

def probe(s,mode):
    base=Path('r03c_data/D19')
    msg=json.loads((base/'10.response').read_bytes())['choices'][0]['message']
    first,=msg['tool_calls']
    assert first['function']['name']=='execute_plan'
    ref=json.loads(first['function']['arguments'])['ref']
    rec,=[e['record'] for e in map(json.loads,next(base.glob('?'*32+'.jsonl')).open())
          if e['kind']=='workspace_plan' and e['record']['ref']==ref]
    assert rec['args']['frame']=='world'
    s.source='replay'
    result=s.actor('prefix','move',rec['args'])
    assert result['status']=='motion_completed'
    trace=lambda root:(root/'evaluation/trace.jsonl').read_bytes().splitlines()
    assert len(trace(s.arm.run))==47 and trace(s.arm.run)==trace(base)[:47]
    s.source='deterministic'
    msg=json.loads(Path('r03d_data/D21',mode+'.response').read_bytes())['choices'][0]['message']
    p,=msg['tool_calls']
    assert p['function']['name']=='preview_move'
    a=json.loads(p['function']['arguments'])
    assert a['frame']=='world'
    def step(n,k,args):
        r=s.actor(n,k,args)
        print(k,r['status'],s.current()['steps'],flush=True)
        return r['status']=='motion_completed' and not s.unknown and not s.current()['locked']
    if not step('branch','move',a):return
    if not step('jaw','gripper',dict(command='close')):return
    f=s.current()['contact_checks']
    if f['empty'] or not f['opposed_recent']:return
    lift=dict(a,xyz_m=[*a['xyz_m'][:2],a['xyz_m'][2]+.08])
    if step('lift','move',lift):step('hold','maintain_pose',dict(reference='last_target',steps=12))

if __name__=='__main__':
    mode=sys.argv[1]
    if mode not in ('baseline','retained'):raise ValueError(mode)
    pins()
    b=Body(dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_anchor'))
    try:
        s=Place(b,'conditional')
        try:probe(s,mode)
        finally:s.close()
    finally:b.close()
