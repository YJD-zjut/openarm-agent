"""R08-F isolated MuJoCo source-support transition, never a real-arm sensor.

MoveIt Task Constructor scopes object/support contact to the lifting stage.
We additionally require that same physical pair in the immediately preceding
closure, both fingers throughout the exception, and no intervening departure.
No action, task, new message, force channel or planner exemption.
"""
from itertools import product
import numpy as np
from backend import put
from plan import PADS,fk,mj
from .release_contact import DEPTH,SPAN


def decide(*,touching,paired,departed,clearance,shift,closing,tau,width):
    """Only a recent, still attached source surface may participate.

    Width is the model's contact impedance transition scale. A history,
    positive clearance and direction matter, not a grace period after lift.
    All lengths in metres. This is an experiment, not a material rating.
    """
    v=np.asarray([clearance,shift,closing,tau,width],float)
    if (not np.isfinite(v).all() or min(tau,width)<=0 or shift<0 or closing<0):
        return True,'unknown'
    away=departed or clearance>=width
    if not touching:
        return away,None
    if away:return True,'returned_after_separation'
    if not paired:return away,'unpaired'
    if clearance < -DEPTH:return away,'deep'
    if shift>SPAN:return away,'drag'
    if closing*tau>DEPTH:return away,'inward_motion'
    return away,None


class Geometry:
    def __init__(self,s):
        m=s.m
        self.name=s.planner.allowed
        self.g=m.geom(self.name).id
        self.t=m.geom('front_table').id
        self.pads={m.geom(k).id for k in PADS}
        self.dt=float(m.opt.timestep)
        self.tau,self.width=map(float,(m.geom_solref[self.g,0],m.geom_solimp[self.g,2]))
        if (self.dt!=.001 or self.tau<2*self.dt or self.width<=0 or
                not (m.geom_solref[self.g]==m.geom_solref[self.t]).all() or
                not (m.geom_solimp[self.g]==m.geom_solimp[self.t]).all() or
                not all(m.geom_type[i]==mj.mjtGeom.mjGEOM_BOX for i in (self.t,self.g)) or
                m.geom_bodyid[self.t]!=0 or m.body_geomnum[m.geom_bodyid[self.g]]!=1):
            raise ValueError('unsupported support pair')
        self.local=np.asarray(list(product((-1.,1.),repeat=3)))*m.geom_size[self.g]
        self.axes=s.d.geom_xmat[self.t].reshape(3,3).copy()
        self.origin=s.d.geom_xpos[self.t]+self.axes[:,2]*m.geom_size[self.t,2]

    def read(self,d):
        # Position fields and solved contacts refer to the same pre-integration
        # state. Do not mix a post-step qpos with these distances.
        corners=(self.local@d.geom_xmat[self.g].reshape(3,3).T+
                 d.geom_xpos[self.g]-self.origin)@self.axes
        other=set()
        gaps=[]
        for c in d.contact:
            a,b=map(int,c.geom)
            if self.g not in (a,b):continue
            k=b if a==self.g else a
            if c.efc_address<0 or c.exclude or not np.isfinite(c.dist):
                raise ValueError('inactive or invalid pair')
            other.add(k)
            if k==self.t:gaps.append(float(c.dist))
        if other-self.pads-{self.t} or not np.isfinite(corners).all():
            raise ValueError('foreign pair or unknown pose')
        gap=min([float(corners[:,2].min()),*gaps])
        return corners[:,:2],gap,bool(gaps),self.pads<=other


class SourceSupport:
    """Only the step loop's table predicate changes. No mask in planner.check."""
    _closing=None
    _lift=None

    def move(self,q,f,label):
        if label=='close':
            self._closing=None
            if (self.planner.allowed and not self.planner.payload and not self.locked
                    and self.ops and self.ops[-1]['tool']=='execute_grasp_attempt'):
                try:
                    self._closing=dict(geometry=Geometry(self),op=self.ops[-1],anchor=None)
                except (ValueError,KeyError,IndexError):
                    pass
            try:
                return super().move(q,f,label)
            except BaseException:
                self._closing=None
                raise
        prior,self._closing=self._closing,None
        if (label!='lift' or prior is None or prior['anchor'] is None or self.locked
                or not self.planner.payload or prior['geometry'].name!=self.planner.allowed
                or not self.ops or self.ops[-1] is not prior['op'] or not self.stages
                or self.stages[-1]['label']!='close' or self.stages[-1]['finished_time']!=self.d.time):
            return super().move(q,f,label)
        g=prior['geometry']
        rec=dict(target=g.name,operation=self.ops[-1]['attempt_id'],start_s=float(self.d.time),
                 original_support=bool(self.planner.support),width_m=g.width,tau_s=g.tau,
                 prior_s=prior['support_s'],samples=0,touches=[],departed_s=None,
                 opposition_lost_s=None,failure=None)
        self._lift=dict(prior,record=rec,stage=len(self.stages))
        try:
            result=super().move(q,f,label)
            # Never export the lift's support scope to a transport stage.
            # A motion completion alone is not evidence of actual separation.
            self.planner.support=False
            if rec['departed_s'] is None or 'front_table' in self.touch():
                rec['failure']='no_departure'
                raise ValueError('lift_separation_unconfirmed')
            return result
        finally:
            self._lift=None
            rec.update(end_s=float(self.d.time),locked=bool(self.locked))
            put(self.run/('liftoff-'+rec['operation']+'.json'),rec)

    def forbidden_collision(self):
        bad=super().forbidden_collision()
        p=self._closing
        if bad or p is None:return bad
        g=p['geometry']
        if self.planner.allowed!=g.name:
            self._closing=None
            return bad
        try:
            xy,gap,touching,paired=g.read(self.d)
            if not paired or gap>=g.width:
                p['anchor']=None
            elif touching:
                p['anchor']=xy.copy()
                p['support_s']=float(self.d.time)-g.dt
            p['gap']=gap
        except (ValueError,IndexError,ArithmeticError):
            self._closing=None
        return bad

    def unexpected_table_contact(self,names):
        x=self._lift
        if x is None:
            return super().unexpected_table_contact(names)
        g,r=x['geometry'],x['record']
        try:
            stage=self.stages[-1]
            if (len(self.stages)!=x['stage']+1 or stage['label']!='lift'
                    or stage['initial_time']!=r['start_s'] or self.ops[-1] is not x['op']
                    or self.locked or self.planner.allowed!=g.name
                    or self.layout[g.name]!=self.planner.payload[0]
                    or (np.subtract(stage['nominal_tcp'],stage['initial_tcp'])[:3,3]@g.axes[:,2])<=0):
                raise ValueError('changed transition')
            xy,gap,touching,paired=g.read(self.d)
            if touching!=('front_table' in names) or paired!=(PADS<=names):
                raise ValueError('changed pair')
            shift=float(np.linalg.norm(xy-x['anchor'],axis=1).max())
            closing=max(0.,(x['gap']-gap)/g.dt)
            x['gap']=gap
            gone,reason=decide(touching=touching,paired=paired,departed=r['departed_s'] is not None,
                clearance=gap,shift=shift,closing=closing,tau=g.tau,width=g.width)
            t=float(self.d.time)-g.dt
            r['samples']+=1
            if gone and r['departed_s'] is None:r['departed_s']=t
            if touching and not reason and r['opposition_lost_s'] is not None:
                reason='prior_loss_of_opposition'
            if touching:
                _,rel=self.planner.payload
                slip=float(np.linalg.norm((fk(self.d)@rel)[:3,3]-self.d.qpos[self.layout[g.name]:self.layout[g.name]+3]))
                r['touches'].append(dict(solve_s=t,paired=paired,slip_m=slip,
                    clearance_m=gap,shift_m=shift,inward_m_s=closing,stop=reason))
            # A momentary loss of opposition invalidates the exception, even
            # when it is too short to trigger the native 8-sample load check.
            if not paired and r['opposition_lost_s'] is None:r['opposition_lost_s']=t
        except (ValueError,IndexError,KeyError,TypeError,ArithmeticError):
            reason='unknown'
        r['failure']=reason
        return bool(reason)
