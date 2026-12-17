"""Visible surface interference diagnostic only. No free-space certification."""
import json
from pathlib import Path
import numpy as np
import mujoco as mj
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation, Slerp
from r01_shadow_check import hand
from r01_shadow import cloud

from r01_b2 import rays, kinds, maximum_filter
from types import SimpleNamespace

def compare(model, packet, command, filtered=True, camera=None, arm=None, hand_only=False, rigid=False):
    if command['frame']!='world' or command['yaw_world_rad']!=0:
        raise ValueError('only archived top-down yaw zero')
    d=mj.MjData(model)
    d.qpos[7:9]=packet['jaw']
    mj.mj_kinematics(model,d)
    site=model.site('gripper0_grip_site').id
    rot=lambda b:d.xmat[b].reshape(3,3)
    origin=lambda b,x:d.xpos[b]+rot(b)@x
    base=origin(model.site_bodyid[site],model.site_pos[site])
    inv=rot(model.body('robot0_right_hand').id).T
    shapes=[]
    for g,(n,b) in hand(model).items():
        parent=model.geom_bodyid[g]
        offset=inv@(origin(parent,model.geom_pos[g])-base)
        orientation=inv@rot(parent)@Rotation.from_quat(np.roll(model.geom_quat[g],-1)).as_matrix()
        shapes.append((offset,orientation,model.geom_rbound[g],n,b))
    points=cloud(packet)
    if camera: points={camera:points[camera]}
    if filtered:
        align=Rotation.from_quat(packet['quat']).as_matrix()@inv
        if arm is not None:
            d.qpos[:7]=arm
            mj.mj_kinematics(model,d)
            align=np.eye(3)
            base=packet['eef']
        for g in range(model.ngeom):
            b=model.geom_bodyid[g]
            d.geom_xpos[g]=packet['eef']+align@(origin(b,model.geom_pos[g])-base)
            d.geom_xmat[g]=(align@rot(b)@Rotation.from_quat(np.roll(model.geom_quat[g],-1)).as_matrix()).ravel()
        robot={i for i in range(model.nbody) if model.body(i).name.startswith("gripper0_" if arm is None or hand_only else ("robot0_","gripper0_","mount0_"))}
        if rigid:
            b=model.body("robot0_right_hand").id
            while not model.body_jntnum[b] and b:
                b=int(model.body_parentid[b])
                robot.add(b)
        for c,pts in points.items():
            depth=packet[c+"_z"]
            own=rays(SimpleNamespace(m=model,d=d,robot=robot),packet,c,0)
            visible=kinds(depth,own,.003)=="occupied"
            lo=-maximum_filter(np.where(own>0,-own,-np.inf),size=3)
            keep=visible & (depth<lo-.003)
            points[c]=pts[keep[np.isfinite(depth)&(depth>0)]]
    xyz=np.vstack(list(points.values()))
    tree=cKDTree(xyz)
    start=packet['eef']
    goal=np.array(command['xyz_m'])
    orient=Slerp([0,1],Rotation.from_quat([packet['quat'],[1,0,0,0]]))
    def overlap(pos,R):
        hits=set()
        for off,O,r,n,b in shapes:
            center=pos+R@off
            idx=np.asarray(tree.query_ball_point(center,r),dtype=int)
            for chunk in np.array_split(idx,1+len(idx)//128):
                if chunk.size:
                    inside=(((xyz[chunk]-center)@(R@O))@n.T+b<=0).all(axis=1)
                    hits.update(chunk[inside])
        return hits
    initial=overlap(start,orient(0).as_matrix())
    def score(path):
        lengths=np.linalg.norm(np.diff(path,axis=0),axis=1)
        total=sum(lengths)
        ts=np.linspace(0,total,int(np.ceil(total/.003))+1)
        points=np.stack([np.interp(ts,np.r_[0,lengths.cumsum()],x) for x in np.array(path).T],axis=1)
        counts=[len(overlap(x,r)-initial) for x,r in zip(points,orient(np.clip(ts/total,0,1)).as_matrix())]
        return dict(peak=max(counts),final=counts[-1],samples=len(ts),length=total,
                    overlap_m=float(np.sum(np.array(counts[1:])>0)*ts[1]))
    paths={'direct':[start,goal]}
    for i in range(3):
        for sign in [-1,1]:
            paths[f'{i}/{sign}']=[start,goal+sign*.05*np.eye(3)[i],goal]
    scores={k:score(p) for k,p in paths.items()}
    key=min(scores,key=lambda k:(scores[k]['overlap_m'],scores[k]['length']))
    return dict(scores=scores,choice=key,path=np.array(paths[key]).tolist(),initial=len(initial))

if __name__=='__main__':
    out={}
    for prefix,t in [('fd49863a',4),('6a10197a',3),('5ea0ab19',3)]:
        p,=Path('runs').glob(prefix+'*')
        m=mj.MjModel.from_xml_path(str(p/'actual.xml'))
        a=json.loads((p/f'{t}.response').read_text())['choices'][0]['message']['tool_calls'][0]['function']
        with np.load(p/'1.npz') as packet:
            arm=json.loads((p/'evaluation/trace.jsonl').read_text().splitlines()[9])['state'][1:8]
            out[p.name]={c:compare(m,packet,json.loads(a['arguments']),camera=c) for c in ('agentview','robot0_eye_in_hand',None)}
            out[p.name]['body_diagnostic']=compare(m,packet,json.loads(a['arguments']),arm=arm)
    print(json.dumps(out,indent=2))
