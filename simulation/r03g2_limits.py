"""Offline installation envelope review, never authorize from evaluator geometry."""
import json,os,numpy as np
from pathlib import Path
from r03g_compare import root,events
from r01_shadow import Static
from scipy.spatial.transform import Rotation
def review():
    results={}
    for t in ('G2S03','G2S04','G2S05','G2S09','G2S24','G2S25','G2S26'):
        p=__import__('pathlib').Path(json.loads((root/(t+'-job.json')).read_text())['ledger']['run'])
        if not p.is_absolute() and os.environ.get('EVORUA_RAW_ROOT'):
            p=Path(os.environ['EVORUA_RAW_ROOT'])/p
        s=Static(p/'actual.xml')
        d=np.load(p/'0.npz')
        q=d['arm_q']
        s.d.qpos[:9]=np.r_[q,d['jaw']]
        s.reset(s.d.qpos.copy())
        x,r=s.fk(q)
        points=[]
        for g,b in enumerate(s.m.geom_bodyid):
            if b not in s.robot:continue
            size=s.m.geom_aabb[g,3:]
            center=s.d.geom_xpos[g]+s.d.geom_xmat[g].reshape(3,3)@s.m.geom_aabb[g,:3]
            # Geometry projection, not a collision certificate.
            points.append(float(center[2]-abs(s.d.geom_xmat[g].reshape(3,3)[2])@size))
        table=s.m.geom(6)
        assert int(table.bodyid.item())==1
        results[t]=dict(min_all_robot_aabb_z=min(points),tcp_z=float(x[2]),
                       table_geom=table.name,table_type=int(table.type.item()),table_normal=s.d.geom_xmat[6].reshape(3,3)[:,2].tolist(),
                       installed_base_z=float(d['base_z']),observed_surface=float(d['surface']))
    return results
if __name__=='__main__':
    (root/'G2-limits.json').write_text(json.dumps(review(),indent=2))
