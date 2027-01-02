"""Offline F339. Wrist surface sweeps and unladen position tracking.

No scene id, physical object transform, solution impulse or oracle class goes
into a prediction. Original arm motion and termination compared afterwards.
"""
from io import BytesIO
import json
from hashlib import sha256
from pathlib import Path
import os
import time

import numpy as np
from plan import PADS,fk,mj
from .alignment_path import default_body,path
from .axis_timing import profile,references
from .gap_audit import records,check
from .observed_sweep import scene


def signals(tag):
    h,_,get=records(tag)
    ops=json.loads(get('operations.json'))
    with np.load(BytesIO(get('physics.npz'))) as z:
        clock=z['time']
        for i,st in enumerate(json.loads(get('stages.json'))):
            if st['label']!='alignment':
                continue
            t=st['initial_time']
            op,=[u for u in ops if u['actual_before']['sim_time']<=t<u['actual_after']['sim_time']]
            v=op['alignment']
            snap=json.loads(get(v['snapshot_id']+'.json'))
            check(t==snap['sim_time'] and st['slide_goal']==.044 and 'retiming' not in st,'alignment source')
            j=int((clock<=t+1e-9).sum())-1
            a=z['ctrl'][j,:16].copy()
            check(j>=1 and t-clock[j]<.01 and np.array_equal(a,z['ctrl'][j-1,:16]) and a[-1]==.044,
                  'constant open command')
            q=np.array(snap['joint_state']['position'][9:17])
            end=np.array(snap['tcp_pose']['T_base_tcp'])
            goal=np.array(st['q_goal'])
            wrist=v['estimate']['d435']
            n=st['duration_ms']
            check(int(max(.65,1.9*max(abs(a[8:15]-goal)))*1000)==n,'baseline')
            signal=dict(a=a,q=q,end=end,goal=goal,wrist=wrist,n=n)
            stop=st.get('finished_time',op['actual_after']['sim_time'])
            ix=(clock>=t-1e-9)&(clock<=stop+1e-9)
            samples=np.rint((clock[ix]-t)*1000).astype(int)
            data=dict(source=tag,index=i,at=t,original_ticks=round((stop-t)*1000),
                      finished='finished_time' in st,original_code=h['code'])
            if 'finished_time' not in st:
                when,contacts,*_=json.loads(get('collision.json'))
                check(abs(when-stop)<1e-8,'guard time')
                data['stopped_contacts']=[c for c in contacts if any(s in PADS for s in c)]
            yield data,signal,samples,z['qpos'][ix,9:16]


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


def sweep(d,m,seq,start):
    pads=[m.geom(g).id for g in sorted(PADS)]
    surface=m.geom('block0').id
    gaps=[]
    xy=[]
    early=None
    for i,x in enumerate(seq):
        d.qpos[9:18]=x
        mj.mj_fwdPosition(m,d)
        pair=[mj.mj_geomDistance(m,d,g,surface,.25,None)*1000 for g in pads]
        gaps.append(pair)
        xy.append(fk(d)[:2,3].copy())
        if early is None and any(surface in c.geom and any(g in c.geom for g in pads) for c in d.contact):
            early=i
    k,l=np.unravel_index(np.argmin(gaps),np.shape(gaps))
    delta=np.array(xy)-start[:2,3]
    return dict(first_overlap_ms=early,min_gap_mm=float(gaps[k][l]),min_at_ms=int(k),
        nearest=m.geom(pads[l]).name,last_mm=float(min(gaps[-1])),
        peak_xy_from_start_mm=1000*float(np.linalg.norm(delta,axis=1).max()),
        at_min_xy_from_start_mm=(delta[k]*1000).tolist(),end_xy_from_start_mm=(delta[-1]*1000).tolist())


def estimate(a,q,end,goal,wrist,n):
    m=default_body()
    d,p,_=scene(q,end,end,wrist,[])
    p.payload=p.allowed=None
    out={}
    original=None
    for mode in ('original','uniform','matched','balanced','cartesian'):
        try:
            cmd,meta=commands(m,a[8:15],goal,n,mode)
        except ValueError as err:
            out[mode]=dict(unavailable=str(err))
            continue
        tracked=rollout(m,q,a,cmd)
        ref=np.c_[np.vstack([a[8:15],cmd]),np.full((len(cmd)+1,2),.044)]
        out[mode]=dict(meta=meta,nominal=sweep(d,p.m,ref,end),tracked=sweep(d,p.m,tracked,end),
             end_residual_rad=float(abs(tracked[-1,:7]-goal).max()))
        if mode=='original':original=tracked[:,:7]
    return out,original


def main():
    t0=time.monotonic()
    cache={}
    rows=[]
    for tag in ('332','336','337','338'):
        for data,signal,samples,actual in signals(tag):
            key=sha256(json.dumps(signal,default=lambda a:a.tolist(),sort_keys=True).encode()).hexdigest()
            if key not in cache:
                cache[key]=estimate(**signal)
            pred,arm=cache[key]
            data.update(input_sha256=key,measured_rows=len(samples),
                        peak_rad=float(abs(arm[samples]-actual).max()))
            rows.append(data)
    job=Path(os.environ['R04_OUTPUT'])
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),origins=rows,
        cases={k:v for k,(v,_) in cache.items()},elapsed_s=time.monotonic()-t0,
        scope='Settled zero velocity, mirrored jaw and parked left. Free response, wrist box hypothesis. '
              'Negative gaps after first interference are geometric counterfactuals, not physical penetration.'),
        indent=2,allow_nan=False))


if __name__=='__main__':main()
