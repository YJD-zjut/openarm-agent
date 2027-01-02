"""Pure position-servo forecast for a new, observed wrist patch.

Only the known installation, measured robot state, motor references and a
visible top are inputs. Never returns a grasp, permission or physical contact.
"""
import numpy as np
from plan import mj,PADS
from .alignment_path import default_body,path
from .observed_sweep import scene
from .axis_timing import profile,references


def commands(m,a,b,n,mode):
    if mode=='cartesian':
        return path(a,b,n)
    c,meta=profile(m,n,mode)
    if mode=='original':
        t=np.arange(1,n+1)[:,None]/n
        return a+(b-a)*t*t*(3-2*t),meta
    return references(a,b,np.broadcast_to(c,(len(c),7))),meta


def rollout(m,q,a,cmd):
    d=mj.MjData(m)
    d.qpos[:9]=[0.,0.,0.,1.57,0.,0.,0.,.044,.044]
    d.qpos[9:17]=q
    d.qpos[17]=q[-1]
    d.ctrl[:]=a
    arm=[d.qpos[9:18].copy()]
    for i in range(len(cmd)+450):
        if i<len(cmd):
            d.ctrl[8:15]=cmd[i]
        mj.mj_step(m,d)
        arm.append(d.qpos[9:18].copy())
    return np.array(arm)


def first(d,m,seq):
    pads={m.geom(g).id for g in PADS}
    surface=m.geom('block0').id
    for i,x in enumerate(seq):
        d.qpos[9:18]=x
        mj.mj_fwdPosition(m,d)
        if any(surface in c.geom and not pads.isdisjoint(c.geom) for c in d.contact):
            return i
    return None


def select(a,q,end,goal,wrist,n):
    """Use the original if a correction is unsupported. All real checks remain."""
    if not wrist or wrist['edge']:
        return dict(mode='original',reason='no_intact_patch')
    m=default_body()
    d,p,_=scene(q,end,end,wrist,[])
    p.payload=p.allowed=None
    q0=a[8:15]
    orig,_=commands(m,q0,goal,n,'original')
    t0=first(d,p.m,rollout(m,q,a,orig))
    result=dict(mode='original',original_first_ms=t0)
    if t0 is None:return result
    alternative,_=commands(m,q0,goal,n,'matched')
    ref=np.c_[np.vstack([q0,alternative]),np.full((len(alternative)+1,2),a[-1])]
    nominal=first(d,p.m,ref)
    tracked=first(d,p.m,rollout(m,q,a,alternative))
    result.update(matched_command_first_ms=nominal,matched_body_first_ms=tracked)
    if nominal is None and tracked is None:result['mode']='matched'
    return result


def current(s,a,b,n):
    op=s.ops[-1]
    limb=op.get('alignment',{})
    sid=limb.get('snapshot_id')
    if (not sid or op['status']!='started' or op['tool']!='execute_grasp_attempt'
            or not s.snap or s.snap!=sid):
        raise ValueError('alignment_identity')
    s.current(sid)
    obs=s.get_robot_state()
    q=np.array(obs['joint_state']['position'][9:17])
    end=np.array(obs['tcp_pose']['T_base_tcp'])
    # Left arm is parked in this profile. No object or privileged channels.
    result=select(np.r_[s.d.ctrl[:8],a],q,end,b[:7],limb['estimate']['d435'],n)
    s.current(sid)
    return dict(result,snapshot_id=sid)
