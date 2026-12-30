"""Post-exit audit: visible intervals and actual contacts are separate evidence."""
import json,sys
from pathlib import Path
import numpy as np
from rua_r06.reconcile import lines
from rua_r08.replay import replay
from rua_r08.trace_plan import audit
from rua_r08.relations import signed_span

def inspect(p):
    ev=lines(next(p.glob('?'*32+'.jsonl')))
    measurements={e['call_id']:e['result']['visible_region'] for e in ev if e['kind']=='receipt' and 'visible_region' in e['result']}
    plans=[]
    for plan in replay(p):
        r=plan['relation']
        if not r:continue
        for i,*_ in r['rows']:
            bounds=np.array(measurements[i]['inner_world_min_max_m'])*1000
            plans.append(dict(ref=plan['ref'],source=i,interior_z_mm=bounds[:,2].tolist(),
                pad_z_mm=[v[2] for v in r['pad_outer_world_mm']],
                rounded_world_span_mm=signed_span(np.array(r['pad_outer_world_mm']),bounds).round(3).tolist()))
    a=lines(p/'evaluation/a11.jsonl')
    samples=[]
    for x in a:
        if x['action']!='close' or x['index'] not in ([7,19],[7,20]):continue
        l,r=np.array(x['pads'])
        v=r-l
        pair,=[p for p in x['pairs'] if p[2:4]==[19,14]]
        samples.append(dict(index=x['index'],finger=x['fingers'],along_pad_segment=(np.array(pair[5])-l)@v/(v@v),
            normal_dot=-np.array(pair[6])@v/np.linalg.norm(v),error=x['error']))
    assert len(samples)==2 and samples[0]['along_pad_segment']>0>samples[1]['along_pad_segment']
    return dict(wire=audit(p),visible=plans,contact=samples)
if __name__=='__main__':print(json.dumps(inspect(Path(sys.argv[1])),indent=2))
