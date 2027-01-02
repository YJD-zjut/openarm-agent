"""F277. Frozen OpenArm plan queries and calibrated 10 ms neighbors only."""
from collections import Counter
from time import perf_counter
import json
import numpy as np
from model import make,axes,table,half
from plan import Planner,mj,fk
from transport08 import routes
from rua_r08m.foundation.probe import scene
from .area_probe import fact
from .gap_audit import records
from .place_ik import search


def study(tag='271',*,retry_only=False):
    assert __debug__
    h,folder,get=records(tag)
    for file in ('layout.json','physics.npz','stages.json'):
        get(file)
    cfg=json.loads(get('config.json'))
    assert cfg['free_yaw08'] and not cfg.get('hybrid11') and not cfg.get('barrier')
    m=make(cfg)
    stages=json.loads(get('stages.json'))
    first=[]
    for call in json.loads(get('events.json'))['calls']:
        if call['tool']!='workspace':continue
        for c in call['result'].get('components',[]):
            v=c['result']
            if c['tool']=='place_on_support' and v.get('reason')=='bounded_transport_search_failed':
                first.append((call,c))
    operations=json.loads(get('operations.json'))
    rows=[]
    for n,(call,c) in enumerate(first):
        result=c['result']
        k=result['operation_number']
        a=operations[k-1]
        assert a['attempt_id']==result['attempt_id'] and not a['partial'] and not a['stages']
        assert not a['halted'] and a['actual_before']['sim_time']==a['actual_after']['sim_time']
        close=max((s for s in stages if s['label']=='close' and
                   s['finished_time']<a['actual_before']['sim_time']),key=lambda s:s['finished_time'])
        plane=close['plane_reference']
        assert plane['source']=='encoder FK, calibrated table' and plane['applied']
        assert plane['at_s']==close['finished_time']
        ref,low=plane['observed_height_m'],plane['estimated_offset_m']
        turn=call['i']+1
        sent=turn<h['cost']['actor_requests'] and fact(tag,str(turn)+'.log')['submitted']
        hints=result.get('body_only_samples',{}).get('base_xy_m_and_nearest_edge_mm',[])
        if sent and hints:
            delivered,=[json.loads(v['content']) for v in fact(tag,str(turn)+'.wire')['messages']
                       if v.get('tool_call_id')==call['id']]
            child,=[x for x in delivered['components'] if x['id']==c['id']]
            assert child['result']['body_only_samples']==result['body_only_samples']
        actual=[a['intent']['x_m'],a['intent']['y_m']]
        old=json.loads(get(f'transport-{k}.json'))
        q=np.asarray(a['actual_before']['joint_state']['position'])
        tests=[]
        for side in ('left','right'):
            p=Planner(m)
            p.explain_sweep=True
            d=mj.MjData(m)
            snap=scene(folder,a,q,d,p,side)
            T=fk(d)
            assert np.max(abs(T-np.asarray(a['actual_before']['tcp_pose']['T_base_tcp'])))<1e-9
            ts=[]
            for idx,xy in enumerate([actual]+([v[:2] for v in hints] if not n and not retry_only else [])):
                x=np.array(xy)
                center=table+axes[:,2]*half[2]
                z=center[2]-axes[:2,2]@(x-center[:2])/axes[2,2]
                args=(m,d,T[:3,:3],x,z,q[9:16].copy(),p)
                start=perf_counter()
                log=[]
                base=routes(*args,log,ref,lower_tcp_above_table=low)
                t=perf_counter()
                row=dict(base_xy_m=xy,source='body_hint' if idx else 'actor',
                    solved=base is not None,stages=Counter(v['result'] for v in log),original_s=t-start)
                if not idx:
                    row['same_stages']=[(r['yaw_delta_deg'],r['result']) for r in log]==[
                         (r['yaw_delta_deg'],r['result']) for r in old]
                    if base is None:
                        extra,trace=search(*args,log,ref,low)
                        row.update(extra=extra is not None,extra_s=perf_counter()-t,
                                   branches=trace,angles=[x.tolist() for x in extra] if extra else None)
                ts.append(row)
            tests.append(dict(latch=snap['sample_s'],phase=side,checks=ts))
        rows.append(dict(operation=k,attempt=a['attempt_id'],call_turn=call['i'],close_s=plane['at_s'],
            height=ref,lower=low,original=[v['result'] for v in old],
            sent_next=sent,hints=hints if sent else [],trials=tests))
    if retry_only:
        assert [r['operation'] for r in rows]==[op['operation_number'] for op in operations
            if op.get('reason')=='bounded_transport_search_failed' and not op['stages']]
    else:
        assert len(rows)==4
    return dict(run=folder.name,rows=rows,scope='Offline IK and sampled rigid sweeps at two neighboring latch observations. No motion, permission, force feedback or claim of infeasibility.')


if __name__=='__main__':print(json.dumps(study(),allow_nan=False,indent=1))
