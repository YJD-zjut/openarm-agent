"""Conditional post-release contact for a bounded local MuJoCo experiment.

Separate from intent, perception, planning and the task evaluator. Only the
independent stop check has access to the simulator contact and pose channels.
No new physical tool or action flag. Never used for real hardware.

MoveIt/FCL conditional collision entry: first identify the pair, then decide
on the solved contact. Never mark a pair always allowed. See README F221–231.
"""
import itertools
import numpy as np
from backend import put
from model import axes
from plan import PADS,collisions,mj,fk


# Existing Sim.step displacement and penetration scales for this particular
# simulated table. Provisional envelope for this local contact comparison.
SPAN=.005
DEPTH=.0015


def verdict(sample):
    """Immediate hazards have no debounce. Geometric overlap alone is inconclusive."""
    s=sample
    if not np.isfinite(list(s.values())).all():
        return 'unknown'
    if s['sides']>1 or not s['open'] or not s['retreat']:
        return 'pinch_or_not_withdrawing'
    if s['support_N']<=0.:
        return 'unsupported'
    if s['min_gap_m'] < -DEPTH or s['max_shift_m']>SPAN:
        return 'penetration_or_motion'
    if s['force_N']>s['force_limit_N'] or s['energy_J']>s['energy_limit_J']:
        return 'impact'
    return None


class PostRelease:
    """Single operation, single released body, first open-hand withdrawal only."""
    def __init__(self,s,name):
        m,d=s.m,s.d
        self.at=float(d.time)
        self.index=len(s.stages)
        self.attempt=s.ops[-1]['attempt_id']
        self.name=name
        self.g=m.geom(name).id
        self.pads={m.geom(k).id for k in PADS}
        self.table=m.geom('front_table').id
        body=m.body(int(m.geom_bodyid[self.g]))
        self.addr=int(body.jntadr[0])
        self.q=int(m.jnt_qposadr[self.addr])
        self.v=int(m.jnt_dofadr[self.addr])
        self.mass=float(body.mass[0])
        self.inertia=body.inertia.copy()
        self.valid=(m.opt.timestep==.001 and m.opt.integrator==mj.mjtIntegrator.mjINT_IMPLICITFAST
            and m.geom_type[self.g]==mj.mjtGeom.mjGEOM_BOX and body.geomnum[0]==1
            and self.addr>=0 and m.jnt_type[self.addr]==mj.mjtJoint.mjJNT_FREE and
            self.q==s.layout[name] and self.mass>0 and np.all(self.inertia>0)
            and np.array_equal(m.geom_pos[self.g],np.zeros(3))
            and np.array_equal(body.ipos,np.zeros(3)) and
            np.array_equal(body.iquat,[1.,0.,0.,0.]) and
            np.array_equal(m.geom_quat[self.g],[1.,0.,0.,0.])
            and not collisions(m,d) and any(set(c.geom)=={self.table,self.g}
                                               and c.efc_address>=0 for c in d.contact))
        self.tau=float(m.geom_solref[self.g,0])
        self.gravity=float(np.linalg.norm(m.opt.gravity))
        self.valid=bool(self.valid and self.tau>=2*m.opt.timestep and self.gravity>0)
        self.box=np.array(list(itertools.product((-1.,1.),repeat=3)))*m.geom_size[self.g]
        self.start=self.corners(d)
        self.tcp=fk(d).copy()
        self.touched=False
        self.report=dict(target=name,operation=self.attempt,start_s=self.at,
                         eligibility=self.valid,samples=0,contact_samples=0,events=[],failure=None)

    def corners(self,d):
        rotation=np.empty(9)
        mj.mju_quat2Mat(rotation,d.qpos[self.q+3:self.q+7])
        return self.box@rotation.reshape(3,3).T+d.qpos[self.q:self.q+3]

    def scope(self,s):
        return (self.valid and not s.locked and s.ops[-1]['attempt_id']==self.attempt
            and s.ops[-1]['tool']=='place_on_support' and s.planner.allowed is None
            and s.planner.payload is None and len(s.stages)==self.index+1
            and s.stages[-1]['label']=='withdraw_vertical'
            and s.stages[-1]['initial_time']==self.at
            and s.stages[-2]['label']=='release' and s.stages[-2]['finished_time']==self.at)

    def assess(self,s):
        m,d=s.m,s.d
        force=table=0.
        minimum=0.
        sides=set()
        # Use the solved impulse at the actual integration step. A geometry-only
        # contact with no active constraint cannot attest to a supporting load.
        for i,c in enumerate(d.contact):
            a,b=map(int,c.geom)
            if self.g not in (a,b):
                continue
            other=b if a==self.g else a
            if other!=self.table and other not in self.pads:
                raise ValueError('other_body')
            active=c.efc_address>=0 and not c.exclude
            f=np.zeros(6)
            if active:
                mj.mj_contactForce(m,d,i,f)
            minimum=min(minimum,float(c.dist))
            if not (np.isfinite(c.dist) and np.isfinite(f).all()):
                raise ValueError('nonfinite_contact')
            if other==self.table:
                sign=-1 if a==self.g else 1
                table+=float(sign*(c.frame.reshape(3,3).T@f[:3])@axes[:,2])
            else:
                sides.add(other)
                force+=float(np.linalg.norm(f[:3]))
        delta=self.corners(d)-self.start
        motion=d.qvel[self.v:self.v+6]
        kinetic=(self.mass*(motion[:3]@motion[:3])+self.inertia@(motion[3:]**2))/2
        rise=max(0.,float(-m.opt.gravity@delta.mean(axis=0)))
        # Free mass displacement under this force for the object's nominal
        # contact time constant. A conservative screen, not a material rating.
        return dict(sides=len(sides),support_N=table,force_N=force,
                    force_limit_N=2*self.mass*SPAN/(self.tau**2),
                    energy_J=float(kinetic+self.mass*rise),energy_limit_J=self.mass*self.gravity*SPAN,
                    min_gap_m=minimum,max_shift_m=float(np.linalg.norm(delta,axis=1).max()),
                    open=bool(d.ctrl[15]==m.actuator_ctrlrange[15,1] and min(d.qpos[16:18])>=.038),
                    retreat=bool((fk(d)[:3,3]-self.tcp[:3,3])@axes[:,2]>=0.))

    def stop(self,s,bad):
        # Identity and scope always precede the conditional decision. Even
        # simultaneous allowed/foreign pairs are passed to the original latch.
        if not self.scope(s):
            return bool(bad)
        info=self.report
        info['samples']+=1
        if any(a!=self.name or b not in PADS for a,b,_ in bad):
            info['failure']='unrelated_collision'
            return True
        if not bad and not self.touched:
            return False
        self.touched=True
        try:
            v=self.assess(s)
            reason=verdict(v)
            if bad and v['sides']!=1:
                reason=reason or 'contact_identity'
            if bad or reason:
                info['events'].append(dict(post_s=float(s.d.time),**v))
            for key in ('force_N','energy_J','max_shift_m'):
                info['peak_'+key]=max(info.get('peak_'+key,0.),v[key])
            info['contact_samples']+=int(bool(bad))
            if bad:
                self.last=float(s.d.time)
            # A brush may persist for several solver ticks. It must detach
            # before leaving this authorized phase, including its final dwell.
            stage=s.stages[-1]
            end=self.at+(stage['duration_ms']+450)*.001
            if s.d.time>=end-1e-8 and s.d.time-getattr(self,'last',s.d.time)<self.tau:
                reason=reason or 'separation_unconfirmed'
        except (IndexError,ValueError,ArithmeticError):
            reason='unknown'
        info['failure']=reason
        return bool(reason)


class ContactReview:
    _release_review=None

    def place(self,*args,**kwargs):
        if self._release_review is not None:
            raise ValueError('occupied_release_review')
        try:
            return super().place(*args,**kwargs)
        finally:
            scope=self._release_review
            self._release_review=None
            if scope is not None:
                put(self.run/('post-release-'+scope.attempt+'.json'),scope.report)

    def release(self):
        name=self.planner.allowed if self.planner.payload else None
        original=self.ops[-1] if self.ops else None
        value=super().release()
        if (name in self.layout and original and original['tool']=='place_on_support'
                and original is self.ops[-1] and not self.locked):
            # A compound prop may have no single geometry by this name.
            # In that case there is no conditional entry for this object.
            gid=mj.mj_name2id(self.m,mj.mjtObj.mjOBJ_GEOM,name)
            if gid>=0 and self.m.geom_type[gid]==mj.mjtGeom.mjGEOM_BOX:
                self._release_review=PostRelease(self,name)
        return value

    def forbidden_collision(self):
        bad=super().forbidden_collision()
        scope=self._release_review
        if scope is None:
            return bad
        return scope.stop(self,bad)
