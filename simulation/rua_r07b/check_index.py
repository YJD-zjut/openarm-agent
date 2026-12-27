"""Offline compatibility: keep actor input and intervention clock separate."""
from pathlib import Path
import sys,json,hashlib
import numpy as np
from rua_perception.observation import Identity,Observation
from rua_r07bm.changes import contrast


def probe(root):
    trace=list(map(json.loads,(root/'clock.jsonl').read_bytes().splitlines()))
    sources=[x['step'] for x in trace if x['kind']=='publish']
    assert sources==sorted(set(sources)) and len(sources)>1
    out={}
    for c in ['agentview','robot0_eye_in_hand']:
        first=prev=None
        scores=[]
        for i in sources:
            p=root/f'r05-frame-{i}.npz'
            with np.load(p) as z:
                assert int(z['step'])==i
                sid=f'{root.name}/{i}/'+hashlib.sha256(p.read_bytes()).hexdigest()
                ident=Identity(sid,sid,c,float(z['time']),'world','archived Panda RGB-D')
                obs=Observation(ident,z[c],z[c+'_z'],z[c+'_K'],z[c+'_T'],dict(state_id=sid,time_s=ident.time_s))
            first=first or obs
            scores.append((i,contrast(first,obs)[0]['mean_change'],contrast(prev or first,obs)[0]['mean_change']))
            prev=obs
        out[c]=dict(from_first=max(scores,key=lambda x:x[1])[0],adjacent=max(scores,key=lambda x:x[2])[0],scores=scores)
    change,=[x['step'] for x in trace if x['kind']=='renderer_change_after_sample']
    out.update(changed_at=change,first_later=min(x for x in sources if x>change))
    return out

if __name__=='__main__':print(json.dumps(probe(Path(sys.argv[1])),indent=2,allow_nan=False))
