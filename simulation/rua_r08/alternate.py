"""Developer analysis of model-selected poses. No change to planning authority."""
from pathlib import Path
import sys,json
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static
from rua_r06.reconcile import lines

def solve(k,goal,seed):
    target=(np.array(goal['xyz']),Rotation.from_quat(goal['quat']))
    q,mm,rad=k.ik(seed,target)
    return dict(mm=mm,rad=rad,meets_existing_resolution=bool(mm<=1 and rad<=.01),
                q4_rad=q[3])

def audit(p,through=None):
    ev=lines(next(p.glob('?'*32+'.jsonl')))
    if through:
        ev=ev[:next(i for i,r in enumerate(ev) if r["id"]==through)+1]
    samples={};seed=None;rows=[];turn=None
    k=Static(p/'actual.xml')
    for e in ev:
        if e['kind']=='preflight':turn=e['turn']
        if e['kind']=='sample':
            samples[e['snapshot_id']]=e['source_index']
            if seed is None:
                with np.load(p/f"{e['source_index']}.npz",allow_pickle=False) as d:seed=d['arm_q']
        if e['kind']!='workspace_plan':continue
        r=e['record'];v=r['prediction']
        if v['end'] is not None:continue
        n=samples[r['snapshot']]
        with np.load(p/f'{n}.npz',allow_pickle=False) as d:
            q=d['arm_q'];k.d.qpos[:7]=q;k.d.qpos[7:9]=d['jaw']
            k.reset(k.d.qpos.copy())
        rows.append(dict(turn=turn,state=r['state'],ref=r['ref'],goal=v['target'],step=n,
           current=solve(k,v['target'],q),initial=solve(k,v['target'],seed)))
    return dict(last_event=ev[-1]['id'],run=p.name,rows=rows,
       scope='Only incomplete local previews. Unscreened static pose residual, not path, clearance or ability. Repeated goals not independent.')
if __name__=='__main__':print(json.dumps(audit(Path(sys.argv[1]),*sys.argv[2:]),allow_nan=False,indent=2))
