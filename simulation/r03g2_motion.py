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

def split_target(s,args):
    from r01_api import resolve,pose
    from r03g_motion import orientation
    x=s.current()
    a=dict(args)
    opts={}
    if 'continuation' in a:
        flag=a.pop('continuation')
        if flag!='contact_checked' or x['contact_checks']!=dict(empty=False,supported=False,opposed_recent=True):raise ValueError('carriage not confirmed')
        opts['continuation']=flag
    if 'motion_criteria' in a:opts['motion_criteria']=criteria(a.pop('motion_criteria'))
    rot=a.pop('orientation',None)
    if 'orientation' in args:
        if not isinstance(rot,dict) or 'yaw_world_rad' in a:raise ValueError('orientation conflict')
        a['yaw_world_rad']=0.
    t=resolve(a,x,s.snapshot,split_goal=True)
    length=np.linalg.norm(np.asarray(t['xyz'])-x['eef'])
    if length<=.5:return
    # Triangle inequality. For this fixed-base hinge chain, the TCP cannot
    # travel farther between any two configurations than twice its reach.
    robot=Static(s.arm.run/'actual.xml')
    m=robot.m
    i=m.site_bodyid[robot.site]
    radius=np.linalg.norm(m.site_pos[robot.site])
    while i and m.body_parentid[i]:
        radius+=np.linalg.norm(m.body_pos[i])
        for j in np.flatnonzero(m.jnt_bodyid==i):
            radius+=2*np.linalg.norm(m.jnt_pos[j])
        i=m.body_parentid[i]
    if not np.isfinite(length) or length>2*radius:raise ValueError('outside arm diameter')
    if rot is not None:
        rot=dict(rot)
        if 'free_roll' in rot:
            flag=rot.pop('free_roll')
            if type(flag)!=bool or set(rot) not in ({'approach_world'},{'closing_world'}):raise ValueError('axis')
            if flag:
                q,proof=free_roll(s.arm.run/'actual.xml',s.arm.data,t['xyz'],*next(iter(rot.items())))
                s.event('axis_resolution',requested=rot,selected=q,**proof)
                rot=dict(quat_xyzw=q)
        t['quat']=orientation(rot,pose(x['quat'])).as_quat().tolist()
    return dict(xyz=t['xyz'],quat=t['quat'],**opts)
