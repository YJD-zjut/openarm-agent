"""Compare E2 nominal geometry to the archived motion. No simulation step or replay."""
import gzip
import json
from pathlib import Path
import os
import sys
import numpy as np
from model import make,mj
from plan import contact_name,collisions,fk


def read(p):
    return json.loads(p.read_bytes())


def review(root):
    cfg=read(root/'config.json')
    op,=read(root/'operations.json')
    st,=read(root/'stages.json')
    calls=read(root/'events.json')['calls']
    args=[json.loads(read(root/f'{i}.response.json')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
          for i in (8,9)]
    nominal=calls[8]['result']
    assert nominal['feasible'] and not nominal['executed']
    assert dict(args[0],after_operation=0)==args[1]==op['intent']
    assert op['halted'] and op['partial'] and op['reason']=='collision_stop'
    assert np.allclose(nominal['goal_tcp'],st['nominal_tcp'],atol=1e-9,rtol=0)
    t0=st['initial_time']
    time,contacts=read(root/'collision.json')
    with gzip.open(root/'sweep.jsonl.gz') as f:
        pairs=json.loads(next(f))
        sweep=np.array(list(map(json.loads,f)))
    assert len(sweep)==round(time*1000) and np.allclose(sweep[:,0],np.arange(len(sweep))*.001)
    palm='openarm_right_hand_collision'
    pair,=[(i,j) for i,j in pairs if i==palm and j.split('__')[0]=='block0']
    ix=1+pairs.index(list(pair))
    bad=sweep[sweep[:,ix]<0]
    assert len(bad) and [pair[1].split('__')[0],palm] in contacts
    with np.load(root/'physics.npz',allow_pickle=False) as p:
        t,q,c=p['time'],p['qpos'],p['ctrl']
    i,=np.where(abs(t-t0)<1.e-8)[0]
    m=make(cfg)
    d=mj.MjData(m)
    pids=tuple(m.geom(k).id for k in pair)
    nominal_q=np.array(st['q_goal'])
    def distances(q0,path):
        samples=[]
        for j,u in enumerate(path):
            d.qpos[:]=q0 if q0.ndim==1 else q0[j]
            d.qpos[9:16]=u
            mj.mj_forward(m,d)
            g=mj.mj_geomDistance(m,d,*pids,float('inf'),None)
            samples.append((g,bool(collisions(m,d)),fk(d)[:3,3].copy()))
        gaps,k,points=zip(*samples)
        return dict(count=len(gaps),min_mm=min(gaps)*1000,endpoint_mm=gaps[-1]*1000,
                    low=int(np.argmin(gaps)),collision_count=sum(k),tcp_at_min_m=points[np.argmin(gaps)].tolist()),np.array(gaps)
    plan,_=distances(q[i],np.linspace(q[i,9:16],nominal_q,
                      2+int(np.max(np.abs(q[i,9:16]-nominal_q))/.015)))
    tau=np.arange(st['duration_ms']+1)[:,None]/st['duration_ms']
    ref=c[i,8:15]+(nominal_q-c[i,8:15])*(tau*tau*(3-2*tau))
    aligned=np.rint(1000*(t[i:]-t0)).astype(int)
    assert np.allclose(ref[aligned],c[i:,8:15],rtol=0,atol=1e-10)
    command,gprev=distances(q[i],ref)
    actual,measured=distances(q[i:],q[i:,9:16])
    j=np.rint(1000*t[i:]).astype(int)
    assert np.allclose(measured,sweep[j,ix],atol=2e-8,rtol=0)
    after=op['actual_after']['sim_time']
    assert abs(after-time)<1e-7 and bad[0,0]<time
    return dict(id=root.name,op=op['attempt_id'],variables=args[0],nominal_goal=nominal['goal_tcp'],
       started=t0,pair=pair,checks=plan,nominal_full_cubic=command,measured_10ms=actual,
       physical_guards=dict(first_negative_s=bad[0,0],last_s=sweep[-1,0],collision_log_time_s=time,
                            min_mm=min(sweep[:,ix])*1000,contacts=contacts),
       aligned_count=int(len(t)-i),command_gap_at_collision_mm=1000*gprev[round(1000*(bad[0,0]-t0))],
       last_aligned=dict(t=t[-1],command_mm=1000*gprev[aligned[-1]],measured_mm=1000*measured[-1],
                         joints_rad=(q[-1,9:16]-c[-1,8:15]).tolist()),
       peak_tracking_rad=st['peak_joint_tracking_rad'],
       limitations='Static scratch uses archived geometry at motion start. Original integration stopped. No trajectory after the guard is observed.')


if __name__=='__main__':
    res=review(Path(sys.argv[1]))
    (Path(os.environ['R04_OUTPUT'])/'gaps.json').write_text(json.dumps(res,allow_nan=False,indent=2))
    print(res['checks'],res['nominal_full_cubic'],res['last_aligned'],flush=True)
