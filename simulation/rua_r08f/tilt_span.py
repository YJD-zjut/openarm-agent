"""F244. Factor yaw and pitch choices on the two fixed camera states."""
from collections import Counter
import json
import os
from time import perf_counter

import numpy as np
from model import axes
from rua_g.geometry import inspect,patch_width
from rua_g2.body import CONFIG,OFFSET
from rua_r08m.chain_scope import body_at,at_pose
from rua_r08m.foundation.upstream import Chain,connect,library
from .preview_probe import first_miss
from .tilt_probe import angled,shifted,leg


def cases(tag):
    b,it,_,s=first_miss(tag)
    t=perf_counter()
    q0=b.d.qpos[9:16].copy()
    g,_=body_at(b.m,b.d.qpos[:18])
    b.cfg['predict09']=True
    b.focus=it
    c=Chain(b.m)
    centre=it['top']-axes[:,2]*(.010+OFFSET[2])
    r,q=inspect(b.m,b.d.qpos,CONFIG,centre,with_solution=True)
    assert q is not None
    T=np.array(r['achieved_tcp'])
    free=dict(achieved=T.tolist(),q=q.tolist(),nominal_pitch_deg=float(np.rad2deg(
            np.arccos(np.clip(-T[:3,2]@axes[:,2],-1,1)))),jaw_normal=float(T[:3,1]@axes[:,2]),
            path_hits=r['sampled_conflicts'],endpoint=b.planner.check(b.d,[q,q]))
    stages=Counter()
    examples={}
    solutions=[]
    paired=[]
    for step in range(5,90,5):
        # Opposite direction of practical approach is covered by a 180° yaw
        # combined with the opposite pitch sign. Keep both closure directions.
        for yaw in range(-180,180,5):
            for tilt in (step,-step):
                T=angled(it,yaw,tilt)
                w=patch_width(it,T[:3,1])
                if not .036<=w<=.078:
                    stages['outside_width']+=1
                    continue
                if any(at_pose(g,d)['outside_including_solver_tolerance'] for d in (T,shifted(T,.081))):
                    stages['outside_arm']+=1
                    continue
                offers=c.solutions(T,q0)
                stages['poses_with_kdl' if offers else 'poses_without_kdl']+=1
                if not offers:
                    continue
                for offer in offers:
                    stage,row,u=leg(b,T,offer)
                    stages[stage]+=1
                    if stage not in ('entry','clear'):
                        examples.setdefault(stage,dict(yaw=yaw,tilt=tilt,**row))
                        continue
                    out=dict(seed=offer['seed'],yaw=yaw,tilt=tilt,projected_mm=w*1000,**row)
                    if stage=='entry' and not paired and row['margin']>0:
                        trial=connect(b.planner,b.d,q0,u)
                        paired.append(dict(yaw=yaw,tilt=tilt,route=trial['status'],nodes=len(trial['path'])))
                    solutions.append(out)
                    if stage=='clear':
                        break
    s.update(free=free,limits_rad=c.bounds.tolist(),stages=stages,examples=examples,
             joint_combinations=72*17*2,local_clear=solutions,route=paired,seconds=perf_counter()-t)
    return s


if __name__=='__main__':
    assert __debug__
    fd=os.dup(1)
    os.dup2(2,1)
    library()
    data={t:cases(t) for t in ('241','242')}
    with os.fdopen(fd,'w') as out:
        print(json.dumps(data,indent=1,allow_nan=False),file=out)
