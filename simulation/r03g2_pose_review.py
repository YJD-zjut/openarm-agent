"""Static whole-hand clearance under the same allowed TCP point. Privileged diagnostic only."""
import numpy as np,json,os
from pathlib import Path
from scipy.spatial.transform import Rotation
from r01_shadow import Static
from limits13 import check,support

def review():
    root=Path(os.environ.get('EVORUA_RAW_ROOT','.'))
    p=root/'runs'/json.load(open('r03c_data/G2S03.json'))['id']
    packet=np.load(p/'0.npz')
    s=Static(p/'actual.xml')
    s.d.qpos[:9]=np.r_[packet['arm_q'],packet['jaw']]
    s.reset(s.d.qpos.copy())
    pos=np.array([.09,.04,.03])
    check(pos,float(packet['base_z']),float(packet['surface']))
    r=Rotation.from_euler('x',np.pi)
    out=[]
    for angle in (0,.4,.8,1.2,1.57):
        rot=Rotation.from_rotvec([0,angle,0])*r
        q,mm,rad=s.ik(packet['arm_q'],(pos,rot))
        s.fk(q)
        lowest=[]
        for g,b in enumerate(s.m.geom_bodyid):
            if not s.m.body(b).name.startswith('gripper0_'):continue
            center=s.d.geom_xpos[g]+s.d.geom_xmat[g].reshape(3,3)@s.m.geom_aabb[g,:3]
            lowest.append(float(center[2]-abs(s.d.geom_xmat[g].reshape(3,3)[2])@s.m.geom_aabb[g,3:]))
        out.append(dict(pitch=angle,tcp=pos.tolist(),envelope_allowed=True,ik_mm=mm,ik_rad=rad,
                        hand_aabb_min_z=min(lowest),privileged_static_hits=s.hits(q)))
    return out
if __name__=='__main__':
    Path('r03c_data/G2-pose-review.json').write_text(json.dumps(review(),indent=2))
