"""B9 parity through current interface. Never part of autonomous prompt."""
from r03c import run,json,sys,time,evaluate,Path
import hashlib

def check(s):
    raw=Path('../../R01/b9/events.jsonl').read_bytes()
    s.source='replay'
    mode=sys.argv[1]
    assert mode in ['original','segmented']
    s.event('control_protocol',mode=mode,sha256=hashlib.sha256(raw).hexdigest())
    first=True
    for i,e in enumerate(map(json.loads,raw.splitlines())):
        if e['kind']!='decision':continue
        intent=e['intent']
        name=intent['name']
        if name=='_evaluation':continue
        a=dict(intent['args'])
        if 'snapshot_id' in a:a['snapshot_id']=s.snapshot['snapshot_id']
        if name=='move' and first:
            first=False
            if mode=='segmented':
                p=s.actor('preview','preview_move',a)
                assert p['status']=='read' and not any(p['prediction']['peak'].values())
                name,a='follow_plan',dict(ref=p['ref'],segments=4)
        r=s.actor('b9-'+str(i),name,a)
        print(name,r['status'],s.current()['steps'])
        if r['status'] not in ('read','motion_completed') or s.unknown or s.current()['locked']:return
    r=s.actor('hold','maintain_pose',dict(reference='last_target',steps=12))
    if r['status']=='motion_completed':evaluate(s,'K1',time.monotonic()+120)
if __name__=='__main__':run(4102,check)
