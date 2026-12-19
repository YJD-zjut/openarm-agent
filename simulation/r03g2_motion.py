"""Panda-only isolated planning; calibrated robot FK, no world object lookup."""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from r01_shadow import Static
from r03g_motion import unit
from r02_motion_criteria import criteria

def progress(cmd,before,after):
    c=criteria(cmd.get('motion_criteria'))
    scale=[c['position_m'],c['rotation_rad']]
    def gap(r):
        return np.array([np.linalg.norm(r['target_minus_actual_world_m']),r['rotation_error_rad']])/scale
    a,b=gap(before),gap(after)
    # Ignore noise within requested convergence. Do not trade off one
    # unfinished dimension against regression of another.
    return bool(np.isfinite([a,b]).all() and (b<=np.maximum(a,1)).all() and
                ((a>=1)&(b<a)).any())

def free_roll(xml,data,xyz,key,direction):
    """Position + one axis IK. Full orientation is never relaxed."""
    axis=2 if key=='approach_world' else 1
    direction=unit(direction)
    s=Static(xml)
    q=np.array(data['arm_q'])
    s.d.qpos[:9]=np.r_[q,data['jaw']]
    s.reset(s.d.qpos.copy())
    def err(u):
        x,r=s.fk(u)
        return np.r_[x-xyz,.16*(r.as_matrix()[:,axis]-direction)]
    a=least_squares(err,np.clip(q,s.lo,s.hi),bounds=(s.lo,s.hi),method='dogbox',gtol=2e-9)
    x,r=s.fk(a.x)
    src=r.as_matrix()[:,axis]
    report=dict(position_m=float(np.linalg.norm(x-xyz)),direction_chord=float(np.linalg.norm(src-direction)),
                evaluations=a.nfev,joint_reference=a.x.tolist())
    # Match local preview solver thresholds. Return exact requested axis.
    if report['position_m']>.001 or report['direction_chord']>.01:
        raise ValueError('local free roll IK unresolved, not proof of unreachability')
    return (Rotation.align_vectors(direction[None],src[None])[0]*r).as_quat().tolist(),report
