"""Deterministic fixture only. No object names or success signals on the wire."""
import json
import numpy as np
import mujoco
from r01_bound import Bound

REV='panda-bound-1'
FINGERS={'gripper0_'+s for s in ('leftfinger','rightfinger','finger_joint1_tip','finger_joint2_tip')}


class Scope:
    def __init__(self, env, path):
        s=env.sim
        self.m=m=s.model._model
        self.d=s.data._data
        self.copy=mujoco.MjData(m)
        env=env.env
        self.width=int(env.control_timestep/env.model_timestep)
        if self.width!=25 or abs(env.model_timestep-m.opt.timestep)>1e-12:
            raise RuntimeError('unsupported backend clock')
        root=m.body('robot0_base').id
        self.parts={}
        for i in range(1,m.nbody):
            j=i
            while j and j!=root:
                j=int(m.body_parentid[j])
            if j:
                n=m.body(i).name
                self.parts[i]='finger' if n in FINGERS else ('palm' if n=='gripper0_right_gripper' else 'arm')
        if not FINGERS|{'gripper0_right_gripper'} <= {m.body(i).name for i in self.parts}:
            raise RuntimeError('unverified gripper topology')
        self.path=path
        self.seen=set()
        self.block=False
        self.bound=None
        original=s.step
        def integrate():
            self.sub+=1
            self.review.record(self.key,(self.step,self.sub),self.contacts(self.d))
            original()
        s.step=integrate

    def begin(self, key, action, center, count):
        if self.block or key[0] in self.seen or key[1]!=REV:
            raise RuntimeError('dispatch blocked')
        self.seen.add(key[0])
        self.key=key
        self.center=center
        self.start=count
        self.t0=self.d.time
        self.step=0
        grants=[('finger','local',a) for a in ('close','carry','release')]
        self.review=Bound(*key,self.width,action,self.parts,grants,
                          [('arm',action),('palm',action)])

    def contacts(self,d):
        rows=[]
        for c in d.contact[:d.ncon]:
            if min(c.geom1,c.geom2)<0:
                return None
            a,b=(int(self.m.geom_bodyid[g]) for g in (c.geom1,c.geom2))
            if a not in self.parts:
                if b not in self.parts:continue
                a,b=b,a
            ok=False
            if b not in self.parts and self.parts[a]=='finger':
                if (self.bound is None and self.review.action=='close' and
                    self.center is not None and self.m.body_jntnum[b]==1 and
                    self.m.jnt_type[self.m.body_jntadr[b]]==0 and
                    np.linalg.norm(c.pos-self.center)<=.039):
                    self.bound=b
                ok=b==self.bound
            rows.append((a,'local' if ok else None))
        return rows

    def boundary(self, count):
        if self.sub!=self.width or abs(self.d.time-self.t0-(count-self.start)*self.width*self.m.opt.timestep)>1e-9:
            self.review.flag((self.step,self.sub),'clock')
        if self.review.first:
            raise ValueError('contact_latch')

    def finish(self,count,error):
        n=count-self.start
        d=self.copy
        d.qpos[:]=self.d.qpos
        d.mocap_pos[:]=self.d.mocap_pos
        d.mocap_quat[:]=self.d.mocap_quat
        mujoco.mj_fwdPosition(self.m,d)
        r=self.review.seal(self.key,n,True,((n,self.width+1),self.contacts(d)))
        self.block=bool(error or r.status!='segment_finished')
        if self.review.action=='release' and not self.block:self.bound=None
        audit=dict(self.review.audit(),start=self.start,end=count,error=error,
                   action=self.review.action,sim_time=float(self.d.time))
        with self.path.open('a') as f:f.write(json.dumps(audit)+'\n')
        return json.dumps(dict(execution=r.execution,revision=REV,steps=n,status=r.status,
                              first=r.first.reason if r.first else None,stop_confirmed=None))
