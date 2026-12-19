"""Conservative arm reach upper bound. Uses robot kinematic geometry only."""
import numpy as np
def upper(m,d):
    site=m.site('gripper0_grip_site').id
    root=m.body('robot0_base').id
    i=int(m.site_bodyid[site])
    radius=np.linalg.norm(m.site_pos[site])
    while i!=root:
        if i<=0:raise ValueError('site not on robot tree')
        radius+=np.linalg.norm(m.body_pos[i])
        for j in np.flatnonzero(m.jnt_bodyid==i):
            if int(m.jnt_type[j])!=3:raise ValueError('hinge tree required')
            radius+=2*np.linalg.norm(m.jnt_pos[j])
        i=int(m.body_parentid[i])
    z=float(d.xpos[root,2]+radius)
    if not np.isfinite(z) or radius<=0:raise ValueError('invalid arm bound')
    return z
