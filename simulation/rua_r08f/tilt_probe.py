"""F243. Offline sealed inputs. No simulation stepping, control or model calls."""
from collections import Counter
import json
import os
from time import perf_counter

import numpy as np
from model import axes,pose
from plan import Rot
from rua_g.geometry import inspect
from rua_g2.body import CONFIG,OFFSET
from rua_r08m.chain_scope import preview_scope,body_at,at_pose
from rua_r08m.foundation.upstream import Chain,connect,library
from .preview_probe import first_miss,evaluate


def angled(item,yaw,degrees):
    """Keep the inherited estimated contact centre, rotate about closing Y."""
    z=axes[:,2]
    R=axes@Rot.from_euler('ZXY',[item['yaw']+np.deg2rad(yaw),np.pi,np.deg2rad(degrees)]).as_matrix()
    return pose(item['top']-z*(.010+OFFSET[2])-R@OFFSET,R)


def shifted(T,h):
    return pose(T[:3,3]+h*axes[:,2],T[:3,:3])


def leg(b,T,offer):
    p=b.planner
    q0=b.d.qpos[9:16].copy()
    q=p.ik(T,np.array(offer['q']))
    if q is None:
        return 'contact_ik',{},None
    u=p.ik(shifted(T,.081),q)
    if u is None:
        return 'above_ik',{},None
    h=b.clearance(b.focus,T[:3,3],T[:3,:3])
    v=u if h==.081 else p.ik(shifted(T,h),u)
    if v is None:
        return 'inspect_ik',{},None
    px=b.projection(b.focus,shifted(T,h))
    edge=float(min(px.min(),([640,480]-px).min()))
    issues={k:bad[0][:2] for k,a,c in [('entry',q0,u),('inspect',u,v),
                ('descend',v,q),('lift',q,u)] if (bad:=p.check(b.d,[a,c]))}
    return ('+'.join(issues) or 'clear'),dict(rise=h,margin=edge,issues=issues,
        joint_travel_rad=float(np.linalg.norm(u-q0))),u


def cases(tag):
    b,item,rows,s=first_miss(tag)
    q0=b.d.qpos[9:16].copy()
    assert all(evaluate(b,item,r['yaw_deg'],np.array(r['seed']))[0]['stage']==r['stage']=='contact_ik'
               for r in rows)
    g,_=body_at(b.m,b.d.qpos[:18])
    s.update(item=item,vertical=preview_scope(g,item['top'],.010),original_reproduced=len(rows))
    b.cfg['predict09']=True
    b.focus=item
    centre=item['top']-axes[:,2]*(.010+OFFSET[2])
    face=angled(item,0,0)
    s['free_position']=[]
    for closing in [None,*face[:3,:2].T,*-face[:3,:2].T]:
        r=inspect(b.m,b.d.qpos,CONFIG,centre,closing)
        s['free_position'].append(dict(axis=None if closing is None else closing.tolist(),
                solved=r['solution_found'],conflicts=r.get('sampled_conflicts')))
    c=Chain(b.m)
    start=perf_counter()
    out=[]
    for step in range(5,66,5):
        for yaw in b.orientations(item):
            for tilt in (step,-step):
                T=angled(item,yaw,tilt)
                stats=dict(yaw=yaw,tilt=tilt,contact=at_pose(g,T)['margin_mm'],
                           above=at_pose(g,shifted(T,.081))['margin_mm'],stages=Counter(),solutions=[])
                out.append(stats)
                for offer in c.solutions(T,q0):
                    stage,row,u=leg(b,T,offer)
                    stats['stages'][stage]+=1
                    if stage not in ('entry','clear'):
                        if row.get('issues'):
                            stats['example']=row['issues']
                        continue
                    if stage=='entry' and not stats['solutions']:
                        trial=connect(b.planner,b.d,q0,u)
                        row.update(route=trial['status'],waypoints=len(trial['path']))
                    stats['solutions'].append(dict(seed=offer['seed'],**row))
    s.update(variable=out,kdl_fk_max_diff=c.fk_diff,seconds=perf_counter()-start)
    return s


if __name__=='__main__':
    assert __debug__
    fd=os.dup(1)
    os.dup2(2,1)
    library()
    data={t:cases(t) for t in ('241','242')}
    with os.fdopen(fd,'w') as out:
        print(json.dumps(data,indent=1,allow_nan=False),file=out)
