"""Developer-only dry study of OF041/042. No actor input or controller dispatch."""
import sys
from pathlib import Path
import json
from time import perf_counter
from collections import Counter
import numpy as np
from scipy.stats import qmc
from model import make, table, axes, half
from plan import Planner, mj, fk
from transport08 import routes
from rua_r08m.foundation.probe import scene, read


def analyze(path, treatment='recorded'):
    events=read(path/'events.json')
    ops=read(path/'operations.json')
    actual=[v['result'] for v in events['calls'] if v['tool']=='place_on_support'
            and v['result'].get('placement_geometry')]
    if not actual:
        return dict(run=path.name,comparison='absent')
    r=actual[0]
    g=r['placement_geometry']
    op=ops[r['operation_number']-1]
    assert not op['halted'] and r['attempt_id']==op['attempt_id']
    assert op['reason']=='bounded_transport_search_failed' and not op['partial']
    q=np.array(op['actual_before']['joint_state']['position'])
    cfg=read(path/'config.json')
    assert cfg['free_yaw08'] and not cfg.get('hybrid11')
    m=make(cfg)
    center=table+axes[:,2]*half[2]
    height=g['height_parameter_m']
    xy0=np.array(g['requested_xy'])
    def z_at(xy):
        return center[2]-axes[:2,2]@(xy-center[:2])/axes[2,2]
    low=g['high_low_tcp_z'][1]-z_at(xy0)
    if treatment!='recorded':
        t=op['actual_before']['sim_time']
        closing=[s for s in read(path/'stages.json') if s['label']=='close' and s['finished_time']<t][-1]
        ref=closing['plane_reference']
        assert ref['source']=='encoder FK, calibrated table'
        measured=ref['estimated_offset_m']
        # Separate the carry-height envelope from the lowering reference.
        # Keep the legacy solver's lower<=height condition on every query.
        if treatment=='close':
            low=measured
        elif treatment!='carry':
            raise ValueError(treatment)
        height=max(measured,height)
    uv=(qmc.Sobol(2,seed=31).random_base2(5)*2-1)*half[:2]
    bank=[xy0]+[(center+axes[:,:2]@v)[:2] for v in uv]
    result=[]
    for edge in ['left','right']:
        p=Planner(m)
        p.explain_sweep=True
        d=mj.MjData(m)
        approx=scene(path,op,q,d,p,edge)
        assert np.allclose(fk(d),np.array(op['actual_before']['tcp_pose']['T_base_tcp']),atol=1e-9,rtol=0)
        rot=fk(d)[:3,:3]
        report=[]
        for xy in bank:
            log=[]
            begin=perf_counter()
            pair=routes(m,d,rot,xy,z_at(xy),q[9:16].copy(),p,log,height,
                        lower_tcp_above_table=low)
            report.append(dict(xy=xy.tolist(),found=pair is not None,
                               checks=dict(Counter(v['result'] for v in log)),
                               blockers=[v['first_predicted_pair'][:2] for v in log if 'first_predicted_pair' in v],
                               s=perf_counter()-begin))
        result.append(dict(edge=edge,approximation=approx,log=report))
    both=[bool(l['found'] and r['found']) for l,r in zip(*[a['log'] for a in result],strict=True)]
    return dict(treatment=treatment,run=path.name,operation=op['operation_number'],attempt=op['attempt_id'],
                first_actual_nominal_both=both[0],sampled_nominal_both=sum(both[1:]),n=len(uv),
                height=height,offset=low,source='Developer. Two bracketing latch samples. Original yaw and checks.',
                tests=result)


if __name__=='__main__':
    v=analyze(Path(sys.argv[1]),*sys.argv[2:])
    print(json.dumps(v,allow_nan=False,indent=1))
