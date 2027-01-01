"""F220 mechanical diagnosis. Unloaded arm replay, never a real command.

Compare reference and predicted pad motion *before* independent prop audit.
See MoveIt Task Constructor pick_place_task.cpp MoveRelative(hand frame -Z),
cartesian_path.cpp and MoveIt CartesianInterpolator for the frame and
midpoint checks. We use our measured joint state, planner and tool convention.
"""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from time import monotonic
import numpy as np

from plan import Planner,PADS,contact_name,mj,fk,Rot
from model import make
from rua_r08m.free_sweep import default_body
from .axis_timing import profile,references
from .body_contour import metrics
from .gap_audit import records,face_bound


def hand_relative(low,rise):
    # Match the original intermediate altitude. No assumption of a level table.
    axis=-low[:3,2]
    if not (rise>0 and axis[2]>0):
        raise ValueError('not_up')
    mid=low.copy()
    mid[:3,3]+=axis*(rise/axis[2])
    return mid


def mid_error(planner,low,up,x,y):
    # Compare a joint interpolation with the Cartesian midpoint (same attitude).
    d=planner.test
    d.qpos[9:16]=.5*(x+y)
    mj.mj_kinematics(planner.m,d)
    pose=fk(d)
    xyz=.5*(low[:3,3]+up[:3,3])
    return dict(translation_mm=1000*float(np.linalg.norm(pose[:3,3]-xyz)),
                rotation_rad=float(Rot.from_matrix(pose[:3,:3]@low[:3,:3].T).magnitude()))


def commands(source):
    """Arm state and original goal height only. No prop geometry or contact data."""
    m=default_body()
    d=mj.MjData(m)
    body=Planner(m)
    for key in ('qpos','qvel','ctrl'):
        getattr(d,key)[:]=source[key]
    for _ in range(source['advance']):
        mj.mj_step(m,d)
    mj.mj_fwdPosition(m,d)
    low=fk(d)
    initial=d.qpos[9:16].copy()
    n=source['n']
    uniform,meta=profile(m,n,'uniform')
    matched,delay=profile(m,n,'matched')
    original,_=profile(m,n,'original')
    modes={'base':original,'uniform':uniform,'split':matched,'half':None}
    # Balance the two measured geometric costs: nominal command sweep
    # against plant response. No increase to nominal ramp speed.
    late=np.asarray(delay['offset_ms'])//2
    t=np.arange(1,len(uniform)+1)[:,None]
    x=np.clip((t-late)/(len(uniform)-late.max()),0.,1.)
    modes['half']=x*x*(3-2*x)
    sequences={}
    for frame in ('world','hand'):
        if frame=='world':
            target=low.copy()
            target[2,3]+=source['rise']
            goal=source['goal']
        else:
            target=hand_relative(low,source['rise'])
            goal=body.ik(target,initial)
            if goal is None:
                raise ValueError('hand_axis_ik')
        error=mid_error(body,low,target,initial,goal)
        assert n==int(max(.65,1.9*np.max(abs(d.ctrl[8:15]-goal)))*1000)
        for name,a in modes.items():
            f=mj.MjData(m)
            f.qpos[:]=d.qpos
            f.qvel[:]=d.qvel
            f.ctrl[:]=d.ctrl
            q=references(d.ctrl[8:15],goal,a)
            stats,arm=metrics(m,f,q)
            stats.update(duration_ms=len(q),midpoint=error)
            sequences[frame+'_'+name]=(stats,q,arm)
    return sequences


def source_for(tag):
    h,p,get=records(tag)
    assert h['termination'] in ('stop','safety_stop') and not h['controller_isolated']
    stage=next(x for x in json.loads(get('stages.json')) if x['label']=='withdraw_vertical')
    t=stage['initial_time']
    with np.load(BytesIO(get('physics.npz')),allow_pickle=False) as states:
        j=int((states['time']<=t+1e-9).sum())-1
        qpos=states['qpos'][j].copy()
        rel=(states['time']-t)*1000
        ix=(rel>=-1e-7)&(rel<=stage['duration_ms']+450+1e-7)
        assert 0<=-rel[j]<10.00001 and stage['slide_goal']==.044 and j>0
        assert np.array_equal(states['ctrl'][j,:16],states['ctrl'][j-1,:16])
        source=dict(qpos=qpos[:18].copy(),qvel=states['qvel'][j,:18].copy(),ctrl=states['ctrl'][j,:16].copy(),
                    advance=round(-rel[j]),n=stage['duration_ms'],goal=np.array(stage['q_goal']),
                    rise=stage['nominal_tcp'][2][3]-stage['initial_tcp'][2][3])
        prior=(np.rint(rel[ix]).astype(int),states['qpos'][ix,9:16].copy())
    return source,prior,qpos,json.loads(get('config.json')),h['termination']


def inspect(qpos,cfg,seq):
    # Only after completing all no-prop rollouts. Frozen near-release pose
    # and sliders provide an offline bound, never a controller input.
    m=make(cfg)
    s=mj.MjData(m)
    s.qpos[:]=qpos
    target,=[i for i in range(m.ngeom) if contact_name(m,i)=='block0']
    pads=[i for i in range(m.ngeom) if contact_name(m,i) in PADS]
    def minimum(path):
        lower=[]
        for q in path:
            s.qpos[9:16]=q
            mj.mj_fwdPosition(m,s)
            lower.append(face_bound(m,s,pads,target))
        j=int(np.argmin(lower))
        return dict(bound_mm=lower[j],row=j,rows=len(path))
    return {key:dict(**stats,reference=minimum(q),tracked=minimum(x))
            for key,(stats,q,x) in seq.items()}


def report():
    start=monotonic()
    inputs={}
    witnesses={}
    results={}
    for tag in ('098','101','145','164','187','218'):
        fields,prior,qpos,cfg,termination=source_for(tag)
        key=sha256(b''.join(np.asarray(v,dtype='<f8').tobytes() for v in fields.values())).hexdigest()
        witnesses[tag]=dict(body_sha256=key,source_result=termination)
        if key in inputs:
            assert np.array_equal(inputs[key][2],qpos)
            continue
        inputs[key]=fields,prior,qpos,cfg
    batches={key:commands(x[0]) for key,x in inputs.items()}
    for key,(_,prior,qpos,cfg) in inputs.items():
        ids,actual=prior
        seq=batches[key]
        error=np.abs(seq['world_base'][2][ids]-actual)
        results[key]=dict(arm_rows=len(ids),peak_observed_error_rad=float(error.max()),cases=inspect(qpos,cfg,seq))
    return dict(sources=witnesses,results=results,seconds=monotonic()-start,model_calls=0,
                scratch_steps=sum(len(q)+450 for s in batches.values() for _,q,_ in s.values()))


if __name__=='__main__':
    assert __debug__
    print(json.dumps(report(),indent=1,allow_nan=False))
