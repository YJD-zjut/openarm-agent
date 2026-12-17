"""Offline signed-offset heuristic, prior images only. No dispatch."""
import json
from pathlib import Path
import numpy as np
from r01_shadow import cloud

def estimates(packet,goal):
    a=cloud(packet)['agentview']
    for radius in (.04,.06,.08):
        mask=(np.linalg.norm(a[:,:2]-goal[:2],axis=1)<radius)&(abs(a[:,2]-goal[2])<.03)
        x=a[mask,0]
        if len(x):
            lo,hi=np.quantile(x,[.05,.95])
            yield dict(radius=radius,n=len(x),mid_mm=500*(lo+hi),offset_mm=1000*(goal[0]-(lo+hi)/2))
        else:
            yield dict(radius=radius,n=0)

for prefix,shift in [('5ea0ab19',0),('5ea0ab19',-.04),('6a10197a',0)]:
    p,=Path('runs').glob(prefix+'*')
    f=json.loads((p/'5.response').read_text())['choices'][0]['message']['tool_calls'][0]['function']
    goal=np.array(json.loads(f['arguments'])['xyz_m'])
    goal[0]+=shift
    for frame in (1,4):
        with np.load(p/f'{frame}.npz',allow_pickle=False) as packet:
            print(json.dumps(dict(run=p.name,shift=shift,frame=frame,goal=goal.tolist(),estimates=list(estimates(packet,goal)))))
