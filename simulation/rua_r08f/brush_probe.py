"""F221 closed-record numerical counterfactual. Never imported by a live writer.

Only the FIRST, previously planned, withdrawal segment, then static reference.
No actor, tool API, controller instance, live state, follow-up or retry. Full
state and target information stay inside the independent post-event audit.
"""
from io import BytesIO
from hashlib import sha256
import gzip
import json
from pathlib import Path
import os

import numpy as np
from scipy.spatial.transform import Rotation
from backend import put
from model import make,axes
from plan import mj,PADS,collisions,fk,Planner
from rua_f.loads import record,channels
from .gap_audit import records
from .retreat_probe import source_for,hand_relative
from .axis_timing import profile,references


def reference(m,source,low,mode):
    if mode=='original':
        # Use backend.Sim.move's exact cubic arithmetic (including operation order).
        a=source['ctrl'][8:15]
        b=source['goal']
        n=source['n']
        return np.array([a+(b-a)*t*t*(3-2*t) for t in (j/n for j in range(1,n+1))])
    target=hand_relative(low,source['rise']) if mode=='hand' else None
    goal=source['goal'] if target is None else Planner(m).ik(target,source['qpos'][9:16].copy())
    delay,meta=profile(m,source['n'],'matched')
    late=np.asarray(meta['offset_ms'])//2
    t=np.arange(1,len(delay)+1)[:,None]
    x=np.clip((t-late)/(len(delay)-late.max()),0.,1.)
    return references(source['ctrl'][8:15],goal,x*x*(3-2*x))


def roll(tag,mode):
    report,p,get=records(tag)
    src,_,_,cfg,termination=source_for(tag)
    m=make(cfg)
    d=mj.MjData(m)
    stages=json.loads(get('stages.json'))
    idx=next(i for i,v in enumerate(stages) if v['label']=='withdraw_vertical')
    st=stages[idx]
    assert stages[idx-1]['label']=='release' and st['initial_time']==stages[idx-1]['finished_time']
    assert st['slide_goal']==.044 and m.opt.timestep==.001 and mj.mj_versionString()=='3.6.0'
    addr=json.loads(get('layout.json'))['block0']
    body=m.body('object0')
    assert body.jntadr[0]>=0 and addr==m.jnt_qposadr[body.jntadr[0]]
    roles={int(m.geom(z).bodyid[0]):'hand' for z in PADS}
    roles[int(m.geom('front_table').bodyid[0])]='table'
    with np.load(BytesIO(get('physics.npz'))) as archive:
        time,q,v,u=(archive[k] for k in ('time','qpos','qvel','ctrl'))
    i=int(np.sum(time<=st['initial_time']+1e-9))-1
    d.qpos[:],d.qvel[:],d.ctrl[:]=q[i],v[i],u[i]
    d.time=time[i]
    assert (u[i,15]==m.actuator_ctrlrange[15,1] and np.array_equal(u[i],u[i-1]) and
            not report['controller_isolated'])
    for _ in range(src['advance']):
        mj.mj_step(m,d)
    mj.mj_forward(m,d)
    assert abs(d.time-st['initial_time'])<1e-8
    assert np.max(np.abs(fk(d)-st['initial_tcp']))<1e-7
    start=float(d.time)
    q0=d.qpos[addr:addr+7].copy()
    initial_tcp=fk(d)
    commands=reference(m,src,initial_tcp,mode)
    k0=round(start*1000)
    saved={round(t*1000)-k0:i for i,t in enumerate(time) if start<t-1e-8<=start+1.1}
    check=[]
    rows=[]
    hits=[]
    close=None
    output=Path(os.environ['R04_OUTPUT'])/(tag+'-'+mode+'.jsonl.gz')
    with gzip.open(output,'xt',compresslevel=2) as log:
        for j in range(len(commands)+450+1100):
            if j<len(commands):
                d.ctrl[8:15]=commands[j]
            assert (np.all(m.actuator_ctrlrange[:,0]<=d.ctrl) and np.all(d.ctrl<=m.actuator_ctrlrange[:,1]))
            pre=float(d.time)
            mj.mj_step(m,d)
            assert np.isfinite(d.qpos).all() and np.isfinite(d.qvel).all()
            err=collisions(m,d,'block0')
            rec=record(mj,m,d,{body.id},roles,'block0',pre)
            hand=[c for c in rec['contacts'] if c['role']=='hand']
            table=[c for c in rec['contacts'] if c['role']=='table']
            if hand:
                hits.append(j)
            f=channels(rec,[0,0,1])
            p=d.qpos[addr:addr+7].copy()
            rot=np.linalg.norm((Rotation.from_quat(np.roll(p[3:],-1))*
                                Rotation.from_quat(np.roll(q0[3:],-1)).inv()).as_rotvec())
            displacement=(p[:3]-q0[:3])*1000
            s=dict(ms=j,table=len(table),hand=len(hand),hand_N=f[3],hand_z_N=f[0],support_z_N=f[1],
                   displacement_mm=displacement.tolist(),angle_deg=float(np.rad2deg(rot)),
                   support_delta_mm=float(displacement@axes[:,2]),tcp=fk(d)[:3,3].tolist(),
                   slide=d.qpos[16:18].tolist(),post_velocity=d.qvel[body.dofadr[0]:body.dofadr[0]+6].tolist())
            print(json.dumps(dict(**s,**rec,other=err),allow_nan=False,separators=(',',':')),file=log)
            rows.append(s)
            if mode=='original' and j+1 in saved:
                ii=saved[j+1]
                check.append((max(abs(d.qpos-q[ii])),max(abs(d.qvel-v[ii])),max(abs(d.ctrl-u[ii]))))
            if err or len({tuple(c['body']) for c in hand})>1:
                close='unexpected_or_two_sided_contact'
                break
    if mode=='original':
        assert bool(hits)==(termination=='safety_stop')
        if hits:
            assert abs(report['cost']['sim_s']-(start+(hits[0]+1)*.001))<1e-7
    arr=np.array([w['displacement_mm'] for w in rows])
    hand=np.array([w['hand_N'] for w in rows])
    lift=np.array([w['support_delta_mm'] for w in rows])
    air=[w['ms'] for w in rows if not w['table']]
    return dict(guard_stop=close,samples=len(rows),contact_ms=len(hits),first_ms=hits[0] if hits else None,
        last_ms=hits[-1] if hits else None,peak_normal_N=hand.max(),normal_impulse_mNs=hand.sum(),
        peak_upward_N=max(w['hand_z_N'] for w in rows),no_table_ms=len(air),
        max_rise_mm=lift.max(),peak_move_mm=np.linalg.norm(arr,axis=1).max(),
        max_angle_deg=max(w['angle_deg'] for w in rows),final_delta_mm=arr[-1].tolist(),
        final_angle_deg=rows[-1]['angle_deg'],final_velocity=rows[-1]['post_velocity'],
        last_450ms_range_mm=np.linalg.norm(arr[-450:]-arr[-1],axis=1).max(),
        table_only_tail_ms=len(rows)-1-max(air+hits+[-1]),reference_sha256=sha256(commands.tobytes()).hexdigest(),
        covered=len(check),peak_error_q_v_ctrl=np.max(check,axis=0).tolist() if check else None)


if __name__=='__main__':
    assert __debug__
    sources=json.loads(Path('rua_r08f/F220/report.json').read_text())['sources']
    assert sources['145']['body_sha256']==sources['187']['body_sha256']
    print(json.dumps(dict(model_calls=0,cohort={t:{m:roll(t,m) for m in ('original','world','hand')}
          for t in ('098','101','145','164','218')}),indent=1,allow_nan=False))
