"""Live changes of user intent in isolated simulation. One physical writer.

A typed instruction can supersede a turn. An informational update cannot.
Neither is a safety channel. Keep the old committed RPC and full wire transcript
even when the rest of a cell is invalidated during generation.
"""
from hashlib import sha256
from time import monotonic_ns
import numpy as np

from plan import fk
from rua_r08m.foundation.retime import load, profile
from .arm_cell import ArmCell
from .upstream.steering import SteeringChannel


TEXT={
    'redirect': ('Change of task. Leave the yellow box in its original place. Instead pick up the '
                 'blue cube, lift it clear of the table and place it at a different empty spot on '
                 'the table. Release it, withdraw your hand and report what actually happened, '
                 'including any uncertainty.'),
    'notice': 'The operator display has connected. Your task is unchanged.',
}
DELAY_MS=650
MIN_SEGMENT_MS=650  # Sim.move duration floor, not a dwell or reaction time
TEXT['redirect_short']=TEXT['redirect']


def stop_reference(base, tick, *, short=False):
    """Sample position, velocity and acceleration in the *same* path coordinate."""
    buf,meta=profile(base)
    if not 0<tick<len(buf)-1:
        raise ValueError('no_remaining_path')
    pva=buf[tick]
    unit=MIN_SEGMENT_MS if short else base
    if base<unit:
        raise ValueError('segment_duration')
    # Path distance in units traversable at the same nominal speed on
    # a minimum-length segment. Rebase at the actual knot for bitwise
    # agreement there. Use Ruckig itself for both velocity-mode solves.
    scale=base/unit
    start=pva.copy()
    if short:
        start[0]=0.
        start[1:]*=scale
    f=load().brake_ms
    n=f(unit,start.ctypes.data,None,0)
    if n<=0 or n>=len(buf)-1-tick:
        raise ValueError('no_earlier_stop')
    tail=np.empty((n+1,3),np.float64)
    if f(unit,start.ctypes.data,tail.ctypes.data,n)!=n or not np.isfinite(tail).all():
        raise ValueError('brake_calculation')
    bounds=np.array(meta['path_bounds_vaj'])*[1.,scale,scale**2]
    if short:
        tail/=scale
        tail[:,0]+=pva[0]
    p,v,a=tail.T
    # Ruckig velocity mode does not impose a position or velocity bound.
    peak=np.array([abs(v).max(),abs(a).max(),abs(np.diff(a)).max()/.001])
    if not (np.allclose(tail[0],pva,atol=1e-10,rtol=0) and
            np.allclose(tail[-1,1:],0.,atol=1e-10,rtol=0) and
            np.all(np.diff(p)>0) and np.min(v)>=-1e-10 and p[-1]<1. and
            np.all(peak<=bounds*(1+1e-9))):
        raise ValueError('brake_envelope')
    info=dict(tick=tick,brake_ms=n,pva=pva.tolist(),fraction=float(p[-1]),
              path_peak_vaj=peak.tolist(),path_bounds_vaj=bounds.tolist(),reference_unit_ms=unit)
    return tail[:,0],info


def stop_commands(s,stage,a,b,tick):
    """Same open hand, same segment, new time law. Check every knot before dispatch."""
    clock=stage['retiming']
    if (s.locked or s.planner.allowed is not None or s.planner.payload is not None
            or stage['label']!='approach' or clock.get('source')!='ruckig'
            or a.shape!=(8,) or b.shape!=(8,) or a[7]!=b[7]
            or a[7]!=s.m.actuator_ctrlrange[15,1] or s.m.opt.timestep!=.001):
        raise ValueError('ineligible_approach')
    p,info=stop_reference(clock['baseline_ms'],tick,short=getattr(s,'short_brake',False))
    commands=a+(b-a)*p[:,None]
    limits=s.m.actuator_ctrlrange[8:]
    if not (np.array_equal(commands[0],s.d.ctrl[8:]) and
            np.isfinite(commands).all() and (commands>=limits[:,0]).all()
            and (commands<=limits[:,1]).all()):
        raise ValueError('brake_command')
    path=np.vstack((s.d.qpos[9:16],commands[:,:7]))
    if s.planner.check(s.d,path):
        raise ValueError('brake_sweep')
    info.update(sweep_nodes=len(path),command_sha256=sha256(commands[1:].astype('<f8').tobytes()).hexdigest(),
                park=commands[-1,:7].tolist())
    return commands[1:],info


def pose(d):
    return dict(sim_s=float(d.time),q=d.qpos[9:16].tolist(),dq=d.qvel[9:16].tolist(),
                ctrl=d.ctrl[8:15].tolist(),slide_m=float(d.qpos[16]),tcp=fk(d)[:3,3].tolist())


class SteeredApproach:
    def segment_progress(self,label,n):
        if label!='approach':
            return super().segment_progress(label,n)
        if self.m.opt.timestep!=.001:
            raise ValueError('simulation_tick')
        buf,meta=profile(n)
        return buf[1:,0],meta

    def approach_brake(self,stage,a,b,tick):
        before=pose(self.d)
        try:
            tail,info=stop_commands(self,stage,a,b,tick)
        except ValueError as exc:
            # No unchecked jump or blind freeze. The original checked segment
            # still owns the controller until its settled boundary.
            stage['braking']=dict(mode='boundary',tick=tick,reason=str(exc),at=before)
            return None
        stage['braking']=dict(mode='profile',at=before,**info)
        self.control_event('brake_accepted',**info)
        return tail

    def move(self,q,f,label):
        result=super().move(q,f,label)
        if label=='approach' and self.steering.has_pending():
            # Parent finished all dynamics, dwell and tracking checks.
            stage=self.stages[-1]
            stage.setdefault('braking',dict(mode='boundary',reason='settling'))
            stage['braking']['end']=pose(self.d)
            self.control_event('approach_interrupted',state=stage['braking']['end'],
                               mode=stage['braking']['mode'])
            if self.steering.peek().kind=='target_moved':
                raise ValueError('visual_target_changed')
            raise ValueError('approach_interrupted_for_new_instruction')
        return result


class SteeredCell(ArmCell):
    def __init__(self,sim,actor,model,events):
        super().__init__(sim,actor,model,events)
        self.channel=sim.steering=SteeringChannel()
        sim.control_event=self.emit
        self.issued_notice=False
        self.notices=[]
        self.when=round(float(sim.d.time)*1000)+DELAY_MS

    def progress(self):
        s=self.sim
        x=self.active
        if (not self.issued_notice and x and s.ops and
                s.ops[-1]['operation_number']==x['operation'] and round(s.d.time*1000)>=self.when):
            self.issued_notice=True
            category=self.actor.operator_input
            msg=TEXT[category]
            t=monotonic_ns()
            if category in ('redirect','redirect_short'):
                self.channel.push_steering(msg,turn=x['turn'],cid=x['cid'])
            else:
                self.notices.append(msg)
            self.emit('operator_input',kind=category,message=msg,cid=x['cid'],turn=x['turn'],
                      operation=x['operation'],expected_ms=self.when,stage=s.stages[-1]['label'],
                      state=pose(s.d),host_ns=t)
        super().progress()

    def prepare(self,i,data,hist):
        if self.prefix is not None:
            raise RuntimeError('unreconciled live response')
        if self.channel.has_pending():
            self.retire(turn=i,calls=[],reason=self.channel.peek().kind)
            if self.timeline:
                self.timeline.anchor=None
            for item in self.channel.drain():
                if item.kind=='user_steer':
                    self.notices.append(item.message)
                else:
                    self.emit('visual_invalidation_delivered',turn=i,kind=item.kind)
        for msg in self.notices:
            hist.append(dict(role='user',content=msg))
            self.emit('operator_delivered',turn=i,message=msg)
        self.notices.clear()
        return super().prepare(i,data,hist)

    def superseded_reason(self):
        event=self.channel.peek()
        return 'visual_target_changed' if event and event.kind=='target_moved' else 'new_instruction'

    def invoke(self,i,cid,tool,args):
        # Multiple envelopes can share a single old response. Always reconcile
        # any already committed prefix before discarding its uncommitted siblings.
        if self.channel.has_pending() and self.prefix is None:
            self.envelopes.pop(cid,None)
            self.emit('superseded',turn=i,cid=cid,tool=tool)
            return dict(status='not_started',dispatched=False,reason=self.superseded_reason())
        return super().invoke(i,cid,tool,args)

    def rpc(self,i,cid,trail,images,name,params,*,live=None):
        if self.channel.has_pending():
            return dict(status='not_started',reason=self.superseded_reason())
        r=super().rpc(i,cid,trail,images,name,params,live=live)
        if self.channel.has_pending():
            # Even a normally completed, noninterruptible operation cannot
            # authorize a new suffix after the old task was superseded.
            r.update(status='stopped',reason=self.superseded_reason())
            self.emit('suffix_invalidated',turn=i,parent=cid,component=r.get('id'))
        return r


def bind(build,fixture):
    if fixture not in TEXT:
        raise ValueError('operator fixture')
    class Body(SteeredApproach,build.sim_class):
        short_brake=fixture=='redirect_short'
    class Pilot(build):
        operator_input=fixture
        runtime_class=SteeredCell
        sim_class=Body
    return Pilot
