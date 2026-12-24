"""Evaluate recorded visibility relative to later measured samples, never dispatch."""
import hashlib
import json
import os
from pathlib import Path
import numpy as np

out=Path(os.environ['R04_OUTPUT'])
source=out.parent/'M01-R06PAIR1'
def read(path):
    return json.loads(path.read_bytes())

def audit(mode):
    raw=read(source/(mode+'.json'))
    root=Path('runs')/raw['run']
    stages=read(root/'stages.json')
    close=next(s for s in stages if s['label']=='close')
    rows=raw['rows']
    later=[r for r in rows if r['sim_s']<close['initial_time']]
    bound=max(r['capture_ns'] for r in later)
    with np.load(root/'physics.npz',allow_pickle=False) as f:
        t=f['time']
        vel=f['qvel'][:,9:16]
    records=[]
    for r in rows:
        data=(root/'stream'/r['file']).read_bytes()
        assert r['evidence']=='sha256:'+hashlib.sha256(data).hexdigest()
        t0=r['sim_s']
        idx=int(np.argmin(abs(t-t0)))
        matches=[s['label'] for s in stages if s['initial_time']<=t0<s['finished_time']]
        record=dict(revision=r['revision'],camera=r['camera'],sim_s=t0,
            phase=matches,nearest_sample_dt_s=float(t[idx]-t0),
            nearest_arm_speed_rad_s=float(np.linalg.norm(vel[idx])),
            latency_ms=(r['ready_ns']-r['capture_ns'])/1e6,
            before_later_preclose_capture=r['ready_ns']<bound,
            inside_dispatch=raw['start']<=r['capture_ns']<=r['ready_ns']<raw['end'])
        records.append(record)
    candidates=[r for r in records if r['inside_dispatch'] and r['before_later_preclose_capture']]
    latencies=[r['latency_ms'] for r in records if r['phase']]
    return dict(run=raw['run'],close_sim_s=close['initial_time'],bound_ns=bound,
        preclose_inside=len(candidates),phase_latency_median_ms=float(np.median(latencies)),
        preclose_cameras=sorted(set(r['camera'] for r in candidates)),records=records)

result={k:audit(k) for k in ['serial','parallel']}
for key,r in result.items():
    print(key,{k:v for k,v in r.items() if k!='records'})
(out/'phase.json').write_text(json.dumps(result,indent=2))
