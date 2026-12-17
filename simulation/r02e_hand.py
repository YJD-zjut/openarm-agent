"""Only robot geometry and measured proprioception. No scene contacts or object poses."""
import numpy as np
from r01_scope import FINGERS

def boxes(m,d):
    site=d.site('gripper0_grip_site')
    R=site.xmat.reshape(3,3)
    out=[]
    for i,b in enumerate(m.geom_bodyid):
        name=m.body(b).name
        if name not in FINGERS|{'gripper0_right_gripper'} or not (m.geom_contype[i] or m.geom_conaffinity[i]):continue
        rot=d.geom_xmat[i].reshape(3,3)
        center=d.geom_xpos[i]+rot@m.geom_aabb[i,:3]
        half=abs(R.T@rot)@m.geom_aabb[i,3:]
        out.append(dict(link=name,center_site_m=(R.T@(center-site.xpos)).tolist(),half_site_m=half.tolist()))
    if not out:raise ValueError('missing gripper geometry')
    axis=d.geom_xpos[72]-d.geom_xpos[69]
    return dict(source='Panda compiled collision AABBs in grip_site axes, outer bounds only',time=float(d.time),
        site_world_m=site.xpos.tolist(),site_to_world=R.tolist(),jaw_axis_world=(axis/np.linalg.norm(axis)).tolist(),boxes=out)

def relation(hand,world):
    x=np.array(hand['site_to_world']).T@(np.array(world)-hand['site_world_m'])
    if not np.isfinite(x).all():raise ValueError('invalid surface')
    return dict(point_site_m=x.tolist(),distance_to_each_box_m=[float(np.linalg.norm(np.maximum(abs(x-b['center_site_m'])-b['half_site_m'],0))) for b in hand['boxes']],limits='Current visible point only. Occluded shape, identity, future contacts and grasp success unknown.')
