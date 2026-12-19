"""Privileged independent diagnostics after execution. Never used by policy."""
import json,sys,hashlib
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from r01_shadow import Static

def audit(d):
    raw=lambda name:list(map(json.loads,(d/name).read_bytes().splitlines()))
    s=Static(d/'actual.xml')
    states=raw('evaluation/trace.jsonl')
    a=raw('control/audit.jsonl')
    def reset(i):
        s.reset(np.array(states[i-1]['state'][1:1+s.m.nq]))
        return s.d.qpos[:7].copy()
    rows=[]
    for i,seg in enumerate(a[1:]):
        cmd=seg['cmd']
        q=reset(seg['start'])
        rec=dict(start=seg['start'],end=seg['end'],action=seg['action'],error=seg['error'],
                 receipt=seg['receipt']['status'],end_facts=seg['end46']['contact_facts'])
        if 'xyz' in cmd:
            R=Rotation.from_quat(cmd['quat'])
            j,e,r=s.ik(q,(np.array(cmd['xyz']),R))
            rec.update(ik_error_mm=e,ik_error_rad=r,ik_pose_contacts=s.hits(j),target=cmd)
        hits=set()
        for step in range(seg['start']+1,seg['end']+1):
            q=reset(step)
            hits.update(s.hits(q))
        if seg['end']==seg['start']:q=reset(seg['end'])
        x,rot=s.fk(q)
        if 'xyz' in cmd:
            rec.update(residual_mm=float(1000*np.linalg.norm(x-cmd['xyz'])),residual_rad=(rot*R.inv()).magnitude())
        rec.update(measured_fk_m=x.tolist(),sampled_contacts=sorted(hits),
                   velocity_norm_rad_s=float(np.linalg.norm(states[seg['end']-1]['state'][1+s.m.nq:1+s.m.nq+7])))
        rows.append(rec)
    q=reset(10)
    _,e,r=s.ik(q,(np.array([8.,0.,.2]),Rotation.from_quat([1,0,0,0])))
    assert e>1000
    return dict(unreachable_control_mm=e,segments=rows)

if __name__=='__main__':
    for name in sys.argv[1:]:
        log=Path(name)
        d=Path(log.read_text().splitlines()[0])
        data=audit(d)
        print(log.name,len(data['segments']),[(i['end'],i.get('error')) for i in data['segments']])
        (Path('r03c_data')/(log.name+'-fk.json')).write_text(json.dumps(data,indent=2,allow_nan=False))
