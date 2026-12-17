"""Retrospective B23. Worker-only cached history. No post-close predictor input."""
import json
import hashlib
from pathlib import Path
import numpy as np

def predictor(h):
    delta=(h[-1,:3]-h[-2,:3])*1000
    return {'still':np.zeros(3),'constant':2*delta,'one_interval':delta}

def audit(p):
    rows=list(map(json.loads,(p/'evaluation/a11.jsonl').read_text().splitlines()))
    start=next((i for i,x in enumerate(rows) if x['action']=='close'),None)
    if start is None:return
    before=rows[start-1]
    assert before['terminal'] and before['action']=='move'
    matches=[]
    for f in p.glob('*.npz'):
        with np.load(f,allow_pickle=False) as packet:
            h=packet['history']
            if abs(float(packet['time'])-before['time'])<1e-7 and len(h)>=2:
                assert np.array_equal(h[-1,:3],packet['eef'])
                matches.append((f.name,h))
    (file,h),=matches
    estimates=predictor(h)
    end=next(i for i in range(start,len(rows)) if rows[i]['time']>=before['time']+.1-1e-8)
    assert abs(rows[end]['time']-before['time']-.1)<1e-7
    assert all(x['action']=='close' and not x['fingers'] for x in rows[start:end+1])
    actual=(np.array(rows[end]['tcp'])-before['tcp'])*1000
    return dict(run=p.name,file=file,history_sha=hashlib.sha256(h.tobytes()).hexdigest(),
                last_two=h[-2:,:3].tolist(),actual_mm=actual.tolist(),
                errors_mm={key:float(np.linalg.norm(actual-v)) for key,v in estimates.items()})

if __name__=='__main__':
    seen=set()
    for p in sorted(Path('runs').glob('*/evaluation/a11.jsonl')):
        x=audit(p.parents[1])
        if x:
            x['duplicate']=x['history_sha'] in seen
            seen.add(x['history_sha'])
            print(json.dumps(x))
