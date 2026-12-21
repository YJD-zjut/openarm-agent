"""Post-answer contact identity and prior-view projection, no policy feedback."""
import json,gzip
from pathlib import Path
import numpy as np
from r03g_ledger import audit
from r03f_evidence import events
from r04_pose_read import packet
from r01_shadow import Static


def review():
    meta=audit('R04S82',True);p=Path(meta['run'])
    plan=next(e for e in events('R04S82') if e['kind']=='workspace_plan' and e['record']['ref']=='p2')
    obs=next(e for e in events('R04S82') if e['kind']=='observation' and e['snapshot']==plan['record']['snapshot'])
    source,z=packet(p,plan,obs['steps'])
    first=next(r for r in map(json.loads,gzip.open('r03c_data/R04S82/a11.jsonl.gz')) if r['error'])
    s=Static(p/'actual.xml');rows=[]
    for a in first['pairs']:
        if not (set(a[2:4]) & {14,15,16,17}):continue
        q=np.array(a[5]);views={}
        for cam in ('agentview','robot0_eye_in_hand'):
            T=z[cam+'_T'];v=(q-T[:3,3])@T[:3,:3];uv=z[cam+'_K']@v
            uv=uv[:2]/uv[2];ij=np.floor(uv).astype(int);inside=bool(v[2]>0 and (ij>=0).all() and (ij<384).all())
            views[cam]=dict(pixel_xy=uv.tolist(),depth_m=float(v[2]),in_frame=inside,
                prior_depth_m=float(z[cam+'_z'][ij[1],ij[0]]) if inside else None)
        rows.append(dict(body_ids=a[2:4],names=[s.m.body(i).name for i in a[2:4]],geom_ids=a[:2],gap_m=a[4],world_contact_m=a[5],prior_projection=views))
    return dict(source=source.name,prior_sim_s=float(z['time']),contact_sim_s=first['time'],contact_index=first['index'],pairs=rows,
        scope='Later privileged contact points projected into earlier camera poses. Not proof of prior visible surface or semantic recognizability. No truth supplied to model.')

if __name__=='__main__':print(json.dumps(review(),indent=2,allow_nan=False))
