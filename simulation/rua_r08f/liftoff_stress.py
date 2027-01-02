"""Offline F291. New matched episode, then independent transition fault injection.

Only the closed episode's verified controls feed the probes. No second writer,
borrowed model decisions, continuation, or intervention in an active episode.
"""
import copy,gzip,json,os
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from backend import Sim
from model import axes
from plan import fk,PADS
from .liftoff import SourceSupport
from .liftoff_pair import run,check


def pack(s):
    return dict(d=copy.copy(s.d),m=s.m,snapshot=copy.deepcopy(dict(
        layout=s.layout,ops=[s.ops[-1]],stages=s.stages,scope=s._lift,lost=s.lost,
        planner=SimpleNamespace(allowed=s.planner.allowed,payload=s.planner.payload,
                                support=s.planner.support))))


def capture():
    tape=[]
    class Capture(SourceSupport):
        def _integrate(self):
            if self._lift is not None:
                if not tape:
                    tape.append(pack(self))
                rec=dict(ctrl=self.d.ctrl.copy())
                tape.append(rec)
                super()._integrate()
                rec.update(q=self.d.qpos.copy(),dq=self.d.qvel.copy())
                return
            return super()._integrate()
    return tape,Capture


class Scratch(SourceSupport,Sim):
    def __init__(self,initial,folder):
        snap=copy.deepcopy(initial['snapshot'])
        self.m=initial['m']
        self.d=copy.copy(initial['d'])
        self._lift=snap.pop('scope')
        self.__dict__.update(snap)
        self.run=folder
        self.locked=False
        self.trace=[]


def scenarios():
    # External inputs in body weights. "hand" applies to the wrist body,
    # leaving the payload free. The three directions use calibrated table axes.
    yield 'rest',0,'prop',np.zeros(3),0.,1
    for w in (.25,4.,20.,80.):
        for axis,col in (('across',0),('down',2)):
            direction=axes[:,col]*(1. if col==0 else -1.)
            yield axis+'-'+str(w),0,'prop',direction*w,0.,1
    for w in (4.,20.,80.):
        yield 'roll-'+str(w),0,'prop',np.zeros(3),w,1
        yield 'return-'+str(w),1,'prop',-axes[:,2]*w,0.,1
    for w in (20.,80.,200.):
        yield 'hand-across-'+str(w),0,'hand',axes[:,0]*w,0.,3
        yield 'hand-down-'+str(w),0,'hand',-axes[:,2]*w,0.,3


def probe(job,tape,case):
    label,after,where,linear,moment,length=case
    folder=job/label
    folder.mkdir()
    s=Scratch(tape[0],folder)
    g=s._lift['geometry']
    rec=s._lift['record']
    s0=s.d.time
    obj=int(s.m.geom_bodyid[g.g])
    arm=int(s.m.body_parentid[s.m.geom_bodyid[next(iter(g.pads))]])
    if where not in ('prop','hand','jaws'):raise ValueError(where)
    jaw=where=='jaws'
    b=int(obj if where=='prop' else arm)
    if jaw:
        check(not s.d.qfrc_applied.any() and not linear.any(),'opening-only probe')
        for i in (16,17):
            j=s.m.joint(i)
            check(j.name=='openarm_right_finger_joint'+str(i-15)
                  and j.qposadr[0]==j.dofadr[0]==i and j.range[0]==0,'wrong joint')
    opening=moment*s.m.actuator_forcerange[15,1]/2 if jaw else 0.
    weight=float(s.m.body_mass[obj]*np.linalg.norm(s.m.opt.gravity))
    wrench=np.r_[linear,axes[:,0]*moment*max(s.m.geom_size[g.g])]*weight
    if jaw:wrench.fill(0.)
    extent=round(length*g.tau/g.dt)
    start=None
    slip=[]
    logs=[]
    exact=0
    stop=None
    check(not s.d.xfrc_applied.any(),'unexpected external input')
    for j,r in enumerate(tape[1:1+s.stages[-1]['duration_ms']]):
        if start is None and (not after or rec['departed_s'] is not None):
            start=j
        active=start is not None and 0<=j-start<extent and bool(wrench.any() or opening)
        s.d.ctrl[:]=r['ctrl']
        if active:
            s.d.xfrc_applied[b]=wrench
            if jaw:s.d.qfrc_applied[16:18]=opening
        try:
            s.step(1)
        except ValueError as exc:
            check(s.locked and str(exc) in ('load_guard_stop','collision_stop'),'unknown stop')
            stop=str(exc)
        finally:
            s.d.xfrc_applied[b]=0.
            if jaw:s.d.qfrc_applied[16:18]=0.
        if start is None or label=='rest':
            check(np.array_equal(s.d.qpos,r['q']) and np.array_equal(s.d.qvel,r['dq']),
                  ('unmatched state',label,j))
            exact+=1
        k,rel=s.planner.payload
        slip.append(float(np.linalg.norm((fk(s.d)@rel)[:3,3]-s.d.qpos[k:k+3])))
        rotation=np.empty(9)
        from plan import mj
        mj.mju_quat2Mat(rotation,s.d.qpos[k+3:k+7])
        all_corners=(g.local@rotation.reshape(3,3).T+s.d.qpos[k:k+3]-g.origin)@g.axes
        shift=float(np.linalg.norm(all_corners[:,:2]-s._lift['anchor'],axis=1).max())
        gap=float(all_corners[:,2].min())
        # step() also forwards a successful terminal state. The recorded
        # solve samples, not that subsequent contact query, drive the guards.
        names=sorted(s.touch())
        logs.append(dict(step=j,active=active,q=s.d.qpos.tolist(),v=s.d.qvel.tolist(),
                    table='front_table' in names,both=PADS<=set(names),lost=s.lost,
                    shift_m=shift,slip_m=slip[-1],lowest_m=gap,stop=stop))
        if stop:break
    with gzip.open(folder/'response.json.gz','xt') as f:
        json.dump(dict(guard=rec,rows=logs),f,allow_nan=False)
    return dict(case=label,body=('both slide joints' if jaw else s.m.body(b).name),
        per_joint_opening_N=float(opening),wrench=wrench.tolist(),steps=len(logs),
        max_jaw_sum_mm=1000*max(sum(x['q'][16:18]) for x in logs),
        first_loss_step=next((1+i for i,x in enumerate(logs) if x['lost']),None),
        first_after_5mm=next((1+i for i,x in enumerate(logs) if x['slip_m']>.005),None),
        applied=sum(r['active'] for r in logs),pre_perturbation_exact=exact,
        lost=max(r['lost'] for r in logs),peak_slip_mm=max(slip)*1000,
        peak_shift_near_table_mm=1000*max((r['shift_m'] for r in logs if r['table']),default=0.),
        min_height_mm=1000*min(r['lowest_m'] for r in logs),
        final_height_mm=logs[-1]['lowest_m']*1000,end_both=logs[-1]['both'],end_table=logs[-1]['table'],
        departed_ms=None if rec['departed_s'] is None else round((rec['departed_s']-s0)*1000),
        stop=stop,transition_stop=rec['failure'])


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    check(__debug__ and job.name=='R08OF291','registered stress')
    tape,cls=capture()
    base=run(job,cls)
    check(base['status']=='completed' and not base['locked'] and len(tape)==1101,'reference')
    np.savez_compressed(job/'lift.npz',**{k:[r[k] for r in tape[1:]] for k in ('q','dq','ctrl')})
    results=[probe(job,tape,case) for case in scenarios()]
    print(json.dumps(dict(base,cases=results,scope='Offline transition response only. No online action. '
        'External loads are applied in the simulation and never offered to the actor. '
        'After a stop the rest of the movement is unobserved.'),allow_nan=False,indent=1))
