"""R03-A01/02. Scratch FK and observed depth only. Never authorizes execution."""
import time, math
import numpy as np
import mujoco as mj
from scipy.spatial.transform import Rotation,Slerp
from scipy.spatial import cKDTree
from r01_shadow import Static,cloud
from r01_b2 import rays,kinds,maximum_filter
from r01_shadow_check import hand

def hand_sampler(s,tree):
    m,d=s.m,s.d
    shapes=hand(m)
    def sample(j):
        d.qpos[:7]=j
        mj.mj_fwdPosition(m,d)
        own=any(all(int(m.geom_bodyid[g]) in s.robot for g in c.geom) for c in d.contact)
        count=[0,0]
        for g,(n,b) in shapes.items():
            center=d.geom_xpos[g]
            pts=tree.data[tree.query_ball_point(center,m.geom_rbound[g])]
            if len(pts):
                count[int(m.body(m.geom_bodyid[g]).name!='gripper0_right_gripper')]+=int(np.sum((((pts-center)@d.geom_xmat[g].reshape(3,3))@n.T+b<=0).all(axis=1)))
        return dict(self_contact=own,palm=count[0],finger=count[1])
    return sample

def predict(xml,p,q,goal,*,locate=False,via=None,inspect_gap=False,profile=False):
    start=time.perf_counter()
    s=Static(xml)
    m,d=s.m,s.d
    q=np.asarray(q,float)
    if q.shape!=(7,) or not np.isfinite(q).all():raise ValueError('joint state')
    d.qpos[:7]=q
    d.qpos[7:9]=p['jaw']
    s.reset(d.qpos.copy())
    x,R=s.fk(q)
    if math.dist(x,p['eef'])>.001 or (R.inv()*Rotation.from_quat(p['quat'])).magnitude()>.01:raise ValueError('FK mismatch')
    clouds=visible_clouds(s,p)
    tree=cKDTree(np.vstack(list(clouds.values())))
    sample=hand_sampler(s,tree)
    a=np.array(goal['xyz'])
    rot=Rotation.from_quat(goal['quat'])
    if via is not None:
        if np.shape(via)!=(3,) or not np.isfinite(via).all():raise ValueError("via")
        via=np.array(via,float)
    goals=[(a,rot)] if via is None else [(via,rot),(a,rot)]
    start_xyz=x.copy()
    N=0
    states=[sample(q)]
    path=[q.tolist()]
    for endpoint,orientation in goals:
        interp=Slerp([0,1],Rotation.concatenate([R,orientation]))
        n=max(1,math.ceil(math.dist(start_xyz,endpoint)/.005),math.ceil((orientation.inv()*R).magnitude()/.05))
        N+=n
        for u in np.linspace(0,1,n+1)[1:]:
            j,e,t=s.ik(q,((1-u)*start_xyz+u*endpoint,interp(u)))
            if e>1 or t>.01 or np.max(abs(j-q))>.3:break
            states.append(sample(j))
            path.append(j.tolist())
            q=j
        start_xyz,R=endpoint,orientation
        if len(path)!=N+1:
            if endpoint is via:N+=max(1,math.ceil(math.dist(via,a)/.005))
            break
    report=dict(target=goal,current=states[0],end=states[-1] if len(path)==N+1 else None,
        peak={k:max(r[k] for r in states) for k in states[0]},samples=len(path),expected=N+1,
        seconds=time.perf_counter()-start,joints=path,visible_points=tree.n,
        limits='Visible depth overlap counts only. Hidden surfaces, arm-environment clearance, closing, load and OSC deviations unknown. Null end means incomplete local IK. Not safety or grasp assurance.')

    if inspect_gap and report['end'] is not None:
        from r03d_aperture import aperture
        d.qpos[:7]=path[-1]
        mj.mj_fwdPosition(m,d)
        report['aperture']=aperture(m,d,tree.data)
    if profile:
        from r03d_path_gap import intervals
        from r03d_aperture import aperture,PAD
        counts=[]
        for j in path:
            d.qpos[:7]=j
            mj.mj_fwdPosition(m,d)
            # A ball containing both complete pad boxes encloses their common gap.
            centers=d.geom_xpos[list(PAD)]
            mid=centers.mean(axis=0)
            radius=np.linalg.norm(centers[0]-mid)+max(m.geom_rbound[g] for g in PAD)
            gap=aperture(m,d,tree.data[tree.query_ball_point(mid,radius)])
            counts.append(None if gap is None else gap['visible_samples'])
        if report.get('aperture') and counts[-1]!=report['aperture']['visible_samples']:
            raise ValueError('inconsistent aperture counts')
        report['gap_path']=intervals(states,path,counts,s.fk)
        report['seconds']=time.perf_counter()-start
    if locate:
        report['overlap_location']=locations(states,path,N,s.fk)
    return report

def locations(states,path,N,fk):
    out={'basis':'Sampled ideal path, not time or OSC. Empty lists do not imply clearance. Finger contact during approach is distinct from closing.'}
    for part in ('palm','finger'):
        spans=[]
        for i,r in enumerate(states):
            if not r[part]:continue
            if not spans or i>spans[-1]['last']+1:
                spans.append(dict(first=i,first_tcp_world_m=fk(np.asarray(path[i]))[0].tolist()))
            spans[-1].update(last=i)
        out[part]=spans
    out['goal_index']=N
    return out


def visible_clouds(s,p):
    clouds=cloud(p)
    for c,points in clouds.items():
        z=p[c+'_z']
        self_z=rays(s,p,c,0)
        mask=(kinds(z,self_z,.003)=='occupied') & (z < -maximum_filter(np.where(self_z>0,-self_z,-np.inf),size=3)-.003)
        clouds[c]=points[mask[np.isfinite(z)&(z>0)]]
    return clouds
