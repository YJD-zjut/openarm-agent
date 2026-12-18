"""Developer-only replay of two earlier D05 decision boundaries, isolated trials."""
import json,time,sys,hashlib
from pathlib import Path
from r03c import run,evaluate

def branch(s):
    count=int(sys.argv[1])
    if count not in (1,2):raise ValueError('branch')
    s.source='replay'
    root=Path('r03c_data/D05')
    ledger,=root.glob('?'*32+'.jsonl')
    raw=ledger.read_bytes()
    moves=[e['intent']['args'] for e in map(json.loads,raw.splitlines()) if e['kind']=='decision' and e['intent']['name']=='move']
    assert len(moves)==3
    s.event('control_protocol',mode='earlier close',prefix=count,sha256=hashlib.sha256(raw).hexdigest())
    def do(name,a,i):
        r=s.actor('fork'+str(i),name,a)
        print(name,r['status'],s.current()['steps'],flush=True)
        return r['status']=='motion_completed' and not s.unknown and not s.current()['locked']
    for i,m in enumerate(moves[:count]):
        if not do('move',m,i):return
    trace=(s.arm.run/'evaluation/trace.jsonl').read_bytes()
    ref=(root/'evaluation/trace.jsonl').read_bytes().splitlines()
    if not trace or len(trace.splitlines())!=s.current()['steps'] or trace.splitlines()!=ref[:s.current()['steps']]:
        raise RuntimeError('unmatched prefix')
    s.source='deterministic'
    if sys.argv[2:]==['settle']:
        if not do('maintain_pose',dict(reference='last_target',steps=12),'settle'):return
    elif sys.argv[2:]==['open']:
        if not do('gripper',dict(command='open'),'open'):return
    elif sys.argv[2:]:raise ValueError('condition')
    if not do('gripper',dict(command='close'),3):return
    if not s.current()['contact_checks']['opposed_recent']:return
    lift=json.loads(Path('r03c_data/C13-original.json').read_bytes())['commands'][4]['cmd']['xyz']
    if not do('move',dict(frame='world',xyz_m=lift,yaw_world_rad=0),4):return
    if do('maintain_pose',dict(reference='last_target',steps=12),5):
        evaluate(s,'K1',time.monotonic()+120)
if __name__=='__main__':run(4102,branch)
