"""F342 sealed-scene comparisons. Offline, no policy, no live dispatch.

Use only an audited alignment goal. Sim.move performs both its original sweep
and the new check. The observer never passes data back to interpolation.
"""
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from time import monotonic

import numpy as np
from backend import Sim,put
from model import make
from plan import mj,PADS,Planner,fk,contact_name
from .gap_audit import check,face_bound,records
from .alignment_probe import signals


class Trial(Sim):
    def __init__(self,root,mode,cfg,row,advance,start):
        self.cfg=cfg
        self.m=m=make(cfg)
        self.d=d=mj.MjData(m)
        self.run=root/mode
        self.run.mkdir()
        self.stages=[]
        self.trace=[]
        self.planner=Planner(m)
        self.locked=False
        self.alignment_profile=None if mode=='original' else mode
        d.time,d.qpos[:],d.qvel[:],d.ctrl[:]=row
        self.step(advance)
        check(abs(d.time-start)<1e-8 and not self.locked and not self.forbidden_collision(),'settled start')
        self.trace.clear()
        self.steps=[]

    def _integrate(self):
        super()._integrate()
        if hasattr(self,'steps'):
            self.steps.append((self.d.time,self.d.qpos.copy(),self.d.ctrl.copy(),self.forbidden_collision()))


def assess(s,stage,tag,phys,target):
    m=s.m
    d=mj.MjData(m)
    pads=[m.geom(g).id for g in sorted(PADS)]
    box,=[i for i in range(m.ngeom) if contact_name(m,i)==target]
    addr=int(m.jnt_qposadr[m.body('object'+target[5:]).jntadr[0]])
    # Independent post-run observer. No contact classification goes into the
    # reference or the physical guards. A negative projection is inconclusive.
    gap=[]
    pos=[]
    travel=[]
    contacts=[]
    for t,q,u,err in s.steps:
        d.qpos[:]=q
        mj.mj_fwdPosition(m,d)
        gap.append(face_bound(m,d,pads,box))
        pos.append(fk(d)[:3,3].copy())
        travel.append(q[addr:addr+3].copy())
        if err:contacts.append([t,err])
    put(s.run/'contacts.json',contacts)
    put(s.run/'stages.json',s.stages)
    out=dict(ticks=len(gap),locked=s.locked,contacts=contacts)
    if not gap:return out
    time,q,u,_=zip(*s.steps)
    np.savez_compressed(s.run/'trace.npz',time=time,qpos=q,ctrl=u,lower_mm=gap,tcp=pos)
    out.update(axis_separation_lower_mm=min(gap),end_lower_mm=gap[-1],
        max_xy_mm=1000*float(np.linalg.norm(np.array(pos)[:,:2]-
                             np.array(stage['initial_tcp'])[:2,3],axis=1).max()),
        max_target_move_after_first_ms_mm=1000*float(np.linalg.norm(np.array(travel)-travel[0],axis=1).max()),
        end_error_rad=float(max(abs(s.d.qpos[9:16]-stage['q_goal']))),
        ctrl_sha256=sha256(np.asarray(u,dtype='<f8').tobytes()).hexdigest(),
        retiming=s.stages[0].get('retiming'))
    if s.alignment_profile is None:
        samples={round(t*1000):i for i,t in enumerate(phys['time'])}
        checks=[]
        for t,q,v,u,_ in s.trace:
            i=samples[round(t*1000)]
            checks.append([max(abs(x-phys[k][i])) for k,x in zip(('qpos','qvel','ctrl'),(q,v,u))])
        out.update(recovered_rows=len(checks),max_q_v_ctrl=np.max(checks,axis=0).tolist())
    return out


def compare(job,tag,idx,target):
    h,p,get=records(tag)
    stages=json.loads(get('stages.json'))
    st=stages[idx]
    t=st['initial_time']
    info,=[r for r,*_ in signals(tag) if r['index']==idx]
    last=json.loads(get('runtime.jsonl').splitlines()[-1])
    check(not h['controller_isolated'] and not h['exception'] and last['event']=='scheduler_closed'
          and not last['unfinished'] and not any(op.get('execution_unknown')
          for op in json.loads(get('operations.json'))),'ownership')
    cfg=json.loads(get('config.json'))
    check(st['label']=='alignment' and st['slide_goal']==.044 and 'latency_steps' not in cfg
          and 'margin11' not in cfg and mj.mj_versionString()=='3.6.0','source')
    root=job/(tag+'-'+str(idx))
    root.mkdir()
    with np.load(BytesIO(get('physics.npz'))) as z:
        phys={k:z[k] for k in ('time','qpos','qvel','ctrl')}
    j=int((phys['time']<=t+1e-9).sum())-1
    row=[x[j] for x in phys.values()]
    advance=round((t-row[0])*1000)
    check(0<=advance<10,'time')
    cases={}
    origin=None
    for mode in ('original','matched','balanced','cartesian'):
        s=Trial(root,mode,cfg,row,advance,t)
        check(np.max(abs(fk(s.d)-np.array(st['initial_tcp'])))<1e-7,'initial FK')
        state=np.r_[s.d.qpos,s.d.qvel,s.d.ctrl]
        if origin is None:origin=state
        check(np.array_equal(origin,state),'initial state')
        tic=monotonic()
        cause=None
        try:
            s.move(np.array(st['q_goal']),.044,'alignment')
        except ValueError as exc:
            cause=str(exc)
        sec=monotonic()-tic
        result=assess(s,st,tag,phys,target)
        cases[mode]=dict(result,stop=cause,move_wall_s=sec)
        if mode=='original':
            check(cause==(None if info['finished'] else 'collision_stop') and
                len(s.steps)==info['original_ticks'] and max(result['max_q_v_ctrl'])<1e-6,'baseline parity')
    return dict(origin=info,advance_ms=advance,target_audit_only=target,cases=cases,
                state_sha256=sha256(origin.astype('<f8').tobytes()).hexdigest())


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    cases=[]
    for args in (('336',69,'block1'),('338',4,'block0'),('332',3,'block0'),('332',100,'block1')):
        cases.append(compare(job,*args))
        put(job/('-'.join(map(str,args))+'.json'),cases[-1])
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),calls=0,
        scope='Frozen alignment only. Sampled post-step face-separation lower bounds, not a continuous guarantee.',
        pairs=cases),indent=2,allow_nan=False))
