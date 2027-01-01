"""F235. Post hoc planning at sealed camera states, no scene writer or action replay."""
from collections import Counter
from io import BytesIO
import json
import os
from pathlib import Path
from time import perf_counter

import numpy as np
from general09 import Monitor
from model import axes,make,mj,pose
from plan import Rot
from rua_r08m.foundation.upstream import Chain,connect,library
from .gap_audit import records
from .seed_probe import body


def first_miss(tag):
    h,_,get=records(tag)
    assert not h['controller_isolated'] and h['termination'] in ('safety_stop','stop','context_limit')
    events=json.loads(get('events.json'))['calls']
    if tag=='188':
        first=next(x for x in events if x['tool']=='prepare_grasp_preview'
                   and x['result'].get('error')=='candidate_search_exhausted')
        choice=json.loads(get(str(first['i'])+'.response.json'))['choices'][0]
        f,=[v['function'] for v in choice['message']['tool_calls'] if v['id']==first['id']]
        assert f['name']==first['tool']
        args=json.loads(f['arguments'])
    else:
        failed={x['id'] for v in events for x in v['result'].get('components',[])
             if x['tool']=='prepare_grasp_preview' and x['result'].get('error')=='candidate_search_exhausted'}
        r=next(x for x in map(json.loads,get('runtime.jsonl').splitlines())
            if x['event']=='program_component' and x['tool']=='prepare_grasp_preview'
            and x['cid'] in failed and x['args']['view']=='d415')
        args=r['args']
    cam,sid,j=args['view'],args['snapshot_id'],args['index']
    assert cam=='d415'
    info=json.loads(get(sid+'.json'))
    shown=json.loads(get(sid+'.surfaces.json'))[cam][j]
    c=[r for r in json.loads(get('candidates.json')) if r['snapshot_id']==sid]
    fit=args.get('fit_wrist',False)
    cfg=json.loads(get('config.json'))
    t=info['frames'][cam]['sim_time']
    # Joint observation at the exact snapshot, stationary world from nearest
    # recorded time. The latter is restricted to the original collision check.
    with np.load(BytesIO(get('physics.npz'))) as x:
        k=int((x['time']<=t+1e-8).sum())-1
        assert 0<=t-x['time'][k]+1e-8<.010001 and k>0
        lag=t-x['time'][k]
        q=x['qpos'][k].copy()
        near=float(np.max(abs(q[18:]-x['qpos'][k-1,18:])))
    q[:18]=info['joint_state']['position']
    assert np.array_equal(q[9:16],c[0]['seed'])
    b=body(dict(cfg,predict09=fit),sid,q)
    b.monitor=Monitor()
    b.log09=lambda row:None
    b.frames={'d435':(None,None,np.array(info['frames']['d435']['T_base_optical']))}
    n=min(len(c),next((n for n in range(64,len(c)) if 'source' not in c[n]),len(c)))
    assert n>=64 and all(v['rejected'] for v in c[:n])
    return b,shown,c[:n],dict(tag=tag,source=sid,view=cam,index=j,fit_wrist=fit,
              span_mm=(np.array(shown['span'])*1000).tolist(),world_age_ms=lag*1000,
              adjacent_world_change=near,first_pass=n,all_rows=len(c))


def rotations(item):
    # Rotate about a visible patch's normal, check required projected jaw span.
    # 0.1 rad is the GenerateGraspPose default. Existing aligned family goes first.
    a,b=item['span']
    for k in range(1,8):
        for sign in (1,-1):
            for base in (0,90,-90,-180):
                yaw=base+np.rad2deg(sign*k*.1)
                r=np.deg2rad(yaw)
                width=a*abs(np.sin(r))+b*abs(np.cos(r))
                if .036<=width<=.078:
                    yield float(yaw)


def evaluate(b,item,yaw,seed):
    q0=b.d.qpos[9:16].copy()
    p=b.planner
    z=axes[:,2]
    center=np.asarray(item['top'])-z*.010
    R=axes@Rot.from_euler('ZX',[item['yaw']+np.deg2rad(yaw),np.pi]).as_matrix()
    result=dict(yaw=yaw,stage='contact_ik')
    q=p.ik(pose(center,R),seed)
    if q is None:
        return result,None
    rise=b.clearance(item,center,R)
    u=p.ik(pose(center+z*.081,R),q)
    if u is None:
        return dict(result,stage='approach_ik'),None
    view=u if rise==.081 else p.ik(pose(center+z*rise,R),u)
    if view is None:
        return dict(result,stage='inspection_ik'),None
    issues={k:[[x,y] for x,y,_ in bad] for k,a,d in [('entry',q0,u),('inspect',u,view),
                ('descend',view,q),('lift',q,u)] if (bad:=p.check(b.d,[a,d]))}
    return dict(result,stage='collision' if issues else 'clear',segments=issues),u


def cases(tag):
    b,item,rows,summary=first_miss(tag)
    q0=b.d.qpos[9:16].copy()
    start=perf_counter()
    outcomes=[]
    route=None
    for r in rows:
        result,u=evaluate(b,item,r['yaw_deg'],np.asarray(r['seed']))
        outcomes.append(result)
        if result['stage']=='collision' and set(result['segments'])=={'entry'} and route is None:
            trial=connect(b.planner,b.d,q0,u)
            route=dict(yaw=result['yaw'],status=trial['status'],nodes=len(trial['path']),
                       seconds=trial['seconds'],checked=trial['checked'])
    def aggregate(items):
        return dict(stages=Counter(r['stage'] for r in items),
             fragments=Counter(','.join(r['segments']) for r in items if r.get('segments')),
             blockers=Counter('/'.join(pairs[0]) for r in items for k,pairs in r.get('segments',{}).items()))
    summary.update(original=aggregate(outcomes),seconds=perf_counter()-start,entry_route=route,
           disagreement=sum(x['stage']!=y['stage'] for x,y in zip(outcomes,rows,strict=True)))
    start=perf_counter()
    chain=Chain(b.m)
    center=np.asarray(item['top'])-axes[:,2]*.010
    variants=[]
    yaws=list(rotations(item))
    clear=[]
    for yaw in yaws:
        R=axes@Rot.from_euler('ZX',[item['yaw']+np.deg2rad(yaw),np.pi]).as_matrix()
        offers=chain.solutions(pose(center,R),q0)
        for v in offers:
            res,u=evaluate(b,item,yaw,np.asarray(v['q']))
            variants.append(res)
            if res['stage']=='clear':
                clear.append(dict(yaw=yaw,proposal=v['seed'],max_joint_rad=float(max(abs(u-q0)))))
                break
    summary['supplement']=dict(**aggregate(variants),angles=len(yaws),clear=clear,
                               seconds=perf_counter()-start)
    return summary


if __name__=='__main__':
    assert __debug__
    # OMPL may log from C++. Keep its output, separate from the JSON report.
    fd=os.dup(1)
    os.dup2(2,1)
    library()
    data={t:cases(t) for t in ('188','204','207','210','219')}
    with os.fdopen(fd,'w') as output:
        print(json.dumps(data,indent=1,allow_nan=False),file=output)
