"""Offline normal and pad-span checks. No simulation or inference."""
import json
from pathlib import Path
import numpy as np

for prefix in ('5aa4534c','5ea0ab19','6a10197a'):
    path,=Path('runs').glob(prefix+'*/evaluation/a11.jsonl')
    values=[]
    for r in map(json.loads,path.open()):
        if r['action']!='close':continue
        hits=[]
        for g,h,a,b,dist,p,n,_ in r['pairs']:
            if a in (19,21):
                g,a,b,n=h,b,a,-np.array(n)
            if b not in (19,21) or a not in (14,15,16,17):continue
            side=int(a>=16)
            start=np.array(r['pads'][side])
            v=r['pads'][1-side]-start
            hits.append((a,b,g,float(n@v/np.linalg.norm(v)),float((p-start)@v/(v@v))))
        assert [list(x[:2]) for x in hits]==[x[:2] for x in r['fingers']]
        for (_,_,g,cos,span),(_,_,ok) in zip(hits,r['fingers']):
            values.append(dict(index=r['index'],geom=g,cos=cos,span=span,allowed=ok))
        if r['error']:break
    print(json.dumps(dict(run=path.parents[1].name,count=len(values),min_cos=min(x['cos'] for x in values if x['allowed']),rejected=[x for x in values if not x['allowed']])))
