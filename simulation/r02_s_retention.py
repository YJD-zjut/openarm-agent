"""Fixed historical choices, new execution IDs. Not autonomous recovery."""
import json,sys,hashlib,time
from pathlib import Path
from r02_fixed import Body,Local
from r01_a11 import pins
from r01_a11_score import evaluate

def run(label):
    if label not in ('b7','b9'):raise ValueError(label)
    path=Path('../../R01')/label/'events.jsonl'
    raw=path.read_bytes();rows=[json.loads(x) for x in raw.splitlines()]
    actions=[r['intent'] for r in rows if r['kind']=='decision' and r['intent']['name']!='_evaluation']
    pins();a=Body(dict(fixture14=3302 if label=='b7' else 4102,initial=0))
    try:
        s=Local(a,'S5')
        try:
            s.source='replay'
            s.event('s04_protocol',source=str(path),sha256=hashlib.sha256(raw).hexdigest(),label=label,scoring='unchanged K1 independent lift and hold')
            for i,intent in enumerate(actions):
                args=dict(intent['args'])
                if 'snapshot_id' in args:args['snapshot_id']=s.snapshot['snapshot_id']
                r=s.actor('historical'+str(i),intent['name'],args)
                print(json.dumps(dict(index=i,name=intent['name'],reply=r)),flush=True)
                if r['status'] not in ('read','motion_completed'):return
            evaluate(s,'K1',time.monotonic()+120)
        finally:s.close()
    finally:a.close()
if __name__=='__main__':run(sys.argv[1])
