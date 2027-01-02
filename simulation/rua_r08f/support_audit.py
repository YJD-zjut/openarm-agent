"""Offline only. Compare post-lift RGB-D with the original loaded sweeps.

Keep both 10 ms latch neighbors. Never use either in support_map or as
evidence of physical success. No controller access or model requests.
"""
from collections import Counter
import json
from time import perf_counter
import numpy as np
from model import axes,table,half,make
from plan import Planner,mj,fk
from transport08 import routes
from rua_r08m.foundation.probe import scene
from .area import sample_points
from .cropped_pair import frame
from .gap_audit import records
from .support_map import measured,describe,ORIGIN


def z_at(xy):
    return ORIGIN[2]-axes[:2,2]@(xy-ORIGIN[:2])/axes[2,2]


def neighbors(folder,m,end,ref,low,points):
    q=np.array(end['joint_state']['position'])
    for side in ('left','right'):
        p=Planner(m)
        p.explain_sweep=True
        d=mj.MjData(m)
        snap=scene(folder,dict(actual_before=end),q,d,p,side)
        T=fk(d)
        assert np.max(abs(T-np.asarray(end['tcp_pose']['T_base_tcp'])))<1.e-9
        checks=[]
        for point in points:
            xy=np.array(point)
            log=[]
            hit=routes(m,d,T[:3,:3],xy,z_at(xy),q[9:16].copy(),p,log,ref,lower_tcp_above_table=low)
            counts=Counter(v['result'] for v in log)
            checks.append(dict(hit=hit is not None,stages=counts,
                trace=[[s['yaw_delta_deg'],s['result']] for s in log]))
        yield dict(side=side,latch_s=snap['sample_s'],at_s=snap['scene_s'],checks=checks)


def compare(tag):
    h,d,get=records(tag)
    for f in ('layout.json','physics.npz'):get(f)
    operations=json.loads(get('operations.json'))
    stages=json.loads(get('stages.json'))
    cfg=json.loads(get('config.json'))
    assert cfg['free_yaw08'] and not cfg.get('hybrid11') and not cfg.get('barrier')
    model=make(cfg)
    episodes=[]
    for call in json.loads(get('events.json'))['calls']:
        for c in call['result'].get('components',[]):
            r=c['result']
            if c['tool']!='execute_grasp_attempt' or r.get('status')!='completed':continue
            k=r['operation_number']
            a=operations[k-1]
            assert a['attempt_id']==r['attempt_id'] and a['stages'][-2:]==['close','lift']
            out=dict(op=k,turn=call['i'],attempt=a['attempt_id'])
            episodes.append(out)
            if not r.get('feedback_end'):
                out['missing']='no_end_exposure'
                continue
            source='feedback/'+r['feedback_end']['evidence_id']+'/'
            for name in ('source.json','d415.npz','d435.npz'):get(source+name)
            end=a['actual_after']
            t=end['sim_time']
            plane,=[s['plane_reference'] for s in stages if s['label']=='close'
                    and a['actual_before']['sim_time']<=s['initial_time']<t]
            assert plane['source']=='encoder FK, calibrated table' and plane['applied']
            upper,low=plane['observed_height_m'],plane['estimated_offset_m']
            wrist=a['alignment']['estimate']['d435']
            surfaces,_=frame(get,a['alignment']['snapshot_id'])
            assert wrist in surfaces
            views=[]
            t0=perf_counter()
            obs=measured(d,c['id'],r,upper,low,wrist,inspect=lambda *v:views.append(v))
            out.update(measured=obs,compute_s=perf_counter()-t0)
            if 'support_map' in r:assert obs==r['support_map']
            hmap,span=views[0]
            bank=sample_points().tolist()
            hits=[i[:2] for i in obs['rows']]
            assert len(hits)==len(set(map(tuple,hits))) and all(xy in bank for xy in hits)
            old=[]
            for o in operations[k:]:
                if o['actual_before']['sim_time']!=t:break
                if o['tool']!='place_on_support':continue
                xy=[o['intent'][key] for key in ('x_m','y_m')]
                step=o['operation_number']
                old.append(dict(xy=xy,step=step,status=o['status'],in_bank=xy in bank))
            points=bank+[v['xy'] for v in old]
            samples=[[x,y,round(1000*min(half[:2]-abs((np.r_[x,y,z_at(np.array([x,y]))]-table)@axes[:,:2])))]
                     for x,y in points]
            scores=describe(hmap,samples,span)['rows']
            out['observed_all']=scores
            assert [scores[bank.index(x)] for x in hits]==obs['rows']
            cases=list(neighbors(d,model,end,upper,low,points))
            robust=[]
            differ=[]
            for j,point in enumerate(points):
                pair=[u['checks'][j]['hit'] for u in cases]
                if all(pair) and j<len(bank):robust.append(point)
                if pair[0]!=pair[1]:differ.append(point)
                if j>=len(bank):
                    v=old[j-len(bank)]
                    native=json.loads(get('transport-'+str(v['step'])+'.json'))
                    trace=[[s['yaw_delta_deg'],s['result']] for s in native]
                    v.update(same_trace=[trace==u['checks'][j]['trace'] for u in cases],
                             matches=[r['hit'] for r in (u['checks'][j] for u in cases)])
            for u in cases:
                for trial in u['checks']:trial.pop('trace')
            out.update(original=old,neighbors=cases,both=robust,disagree=differ,
                supported=[p for p in hits if p in robust],miss=[p for p in robust if p not in hits])
    return dict(tag=tag,run=d.name,episodes=episodes)


if __name__=='__main__':
    assert __debug__
    print(json.dumps(dict(rows=[compare(n) for n in ('250','271','278','292','302','309')],
        scope='After-return RGB-D only. Nominal rigid checks at two latch neighbors for '
              'offline comparison only. Repeated poses. Neither an empty-space test nor efficacy.'),
              indent=1,allow_nan=False))
