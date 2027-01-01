"""F114 static diagnostic. Never imported by an actor.

Cross-check reported, robot-only, unranked XY geometry against both
neighboring reconstructions at the first held pose. No point is executed.
"""
from collections import Counter
import json
from time import perf_counter
import numpy as np
from model import make,table,axes,half
from plan import Planner,mj,fk
from transport08 import routes
from rua_r08m.foundation.probe import scene
from .episode_check import check
from .gap_audit import records
from .area_probe import fact


def scan(tag):
    h,d,get=records(tag)
    for k in ('stages.json','physics.npz','layout.json'):
        get(k)
    m=make(json.loads(get('config.json')))
    events=json.loads(get('events.json'))
    calls=events['calls']
    cam=next(c['result'] for c in calls if c['tool']=='get_robot_snapshot')
    chosen=next(c for c in calls if c['tool']=='prepare_grasp_preview')
    a,=[json.loads(v['function']['arguments']) for v in fact(tag,str(chosen['i'])+'.raw')
          ['choices'][0]['message']['tool_calls'] if v['id']==chosen['id']]
    check(a['snapshot_id']==cam['snapshot_id'],'binding')
    anchor=cam['surfaces'][a['view']][a['index']]['top']
    first=next(c for c in calls if c['tool']=='check_placement')
    r=first['result']
    info=r['body_only_samples']
    received=next(json.loads(u['content']) for u in fact(tag,str(first['i']+1)+'.wire')['messages']
                  if u.get('tool_call_id')==first['id'])
    check(received['body_only_samples']==info and r['executed'] is False,'input')
    points=[v[:2] for v in info['base_xy_m_and_nearest_edge_mm']]
    origin=r['geometry']['current_tcp']
    known=[]
    for c in calls:
        v=c['result']
        if v.get('sim_s')!=r['sim_s']:continue
        if c['tool']=='check_placement':
            known.append((v['geometry']['requested_xy'],v['nominal_route_found']))
        elif c['tool']=='placement_probes':
            known.extend((x['base_xy_m'],x['nominal_clear']) for x in v.get('rows',[]) if 'nominal_clear' in x)
    pts=sorted(set(map(tuple,points+[pt for pt,_ in known])))
    ref=next(s['plane_reference'] for s in json.loads(get('stages.json')) if s['label']=='close')
    check(ref['applied'] and ref['source']=='encoder FK, calibrated table','reference')
    obs=json.loads(get(r['snapshot_id']+'.json'))
    check(r['sim_s']==obs['sim_time'] and r['operation_number']==1,'time')
    q=np.asarray(obs['joint_state']['position'])
    trials=[]
    for side in ('left','right'):
        p=Planner(m)
        data=mj.MjData(m)
        latch=scene(d,dict(actual_before=obs),q,data,p,side)
        check(np.max(abs(fk(data)-np.array(obs['tcp_pose']['T_base_tcp'])))<1e-8,'start')
        center=table+axes[:,2]*half[2]
        tested=[]
        for xy in pts:
            start=perf_counter()
            z=center[2]-axes[:2,2]@(np.array(xy)-center[:2])/axes[2,2]
            logs=[]
            plan=routes(m,data,fk(data)[:3,:3],np.array(xy),z,q[9:16].copy(),p,logs,
                    ref['observed_height_m'],lower_tcp_above_table=ref['estimated_offset_m'])
            tested.append(dict(xy=xy,solved=plan is not None,counts=Counter(x['result'] for x in logs),
                     elapsed_s=perf_counter()-start))
        trials.append(dict(side=side,latch=latch,checks=tested))
    inside=[list(a['xy']) for a,b in zip(*(x['checks'] for x in trials),strict=True) if a['solved'] and b['solved']]
    return dict(tag=tag,turn=first['i'],anchor=anchor,tcp=origin,public=points,
                prior=known,tried_and_clear=[pt for pt,ok in known if ok],
                above_surface_y=[pt for pt in points if pt[1]>anchor[1]],
                dual_reconstruction_clear=inside,both_and_above=[pt for pt in inside if pt[1]>anchor[1]],
                attempts=trials,scope='No dispatch. Reconstructed load interval, no evidence of actual support or release.')


if __name__=='__main__':
    print(json.dumps([scan(t) for t in ('099','100','102','103')],indent=1,allow_nan=False))
