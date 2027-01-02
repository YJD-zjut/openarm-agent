"""Typed simulation steering during an already committed loaded transfer.

The writer remains backend.Sim. Finish its checked trajectory and settling
before cancelling descent. No inference from object state or contact channels.
"""
from .fixtures import CARRY_INPUTS,LIVE_CARRY
from .follow import FollowingCell
from .steering import pose
from .upstream.steering import DuplexController,TurnPreempted

TEXT={
    'redirect_carry': ('Change the destination. Keep hold of the same object for now. '
        'Leave the table point you were carrying it toward clear. Choose a different empty '
        'spot, set the object down there, release it, withdraw and report what actually '
        'happened. Leave the other object alone.'),
    'notice_carry': 'Just a note. I can see the arm moving. Continue the current task.',
}
STOP='carry_interrupted_for_new_instruction'
SURFACE_STOP='new_visible_surface_at_placement_point'
AREA_STOP='visible_surface_entered_landing_area'


class AtCarryBoundary:
    def move(self,q,f,label):
        result=super().move(q,f,label)
        if label=='carry':
            try:
                self.carry_controller.check_preempt()
            except TurnPreempted as exc:
                event=exc.event
                if (event.kind not in ('user_steer','landing_changed') or event is not self.steering.peek() or
                        event.data.get('attempt')!=self.ops[-1]['attempt_id']):
                    raise  # never translate an unrelated reflex or a safety stop
                self.interrupt_turn=event.data['turn']
                self.control_event('carry_interrupted',**event.data,state=pose(self.d),
                                   slide_command_m=float(self.d.ctrl[15]))
                if event.kind=='user_steer':
                    raise ValueError(STOP) from None
                if event.message not in (SURFACE_STOP,AREA_STOP):
                    raise RuntimeError('unbound placement change') from exc
                raise ValueError(event.message) from None
        return result


class CarryCell(FollowingCell):
    def __init__(self,sim,actor,model,events):
        super().__init__(sim,actor,model,events)
        self.controller=sim.carry_controller=DuplexController(steering=self.channel)
        self.controller.add_step_hook(self.input_on_step)
        sim.interrupt_turn=None

    def progress(self):
        x,s=self.active,self.sim
        prior=x.get('last_s') if x else None
        super().progress()
        if (x and s.ops and s.ops[-1]['operation_number']==x['operation']
                and prior!=s.d.time and x.get('last_s')==s.d.time and not s.locked):
            self.controller.notify_native_step(round(s.d.time/s.m.opt.timestep),x)

    def resume_on_step(self,tick,x):
        s=self.sim
        if s.interrupt_turn is not None and x['turn']>s.interrupt_turn:
            # A submitted request or a failed search alone is not motion.
            s.interrupt_turn=None
            self.controller.mark_action_started()
            self.emit('carry_resumed',tick=tick,cid=x['cid'],turn=x['turn'],attempt=x['attempt'],
                      state=pose(s.d),timing=self.controller.telemetry.reaction_latencies_s[-1])

    def input_on_step(self,tick,x):
        self.resume_on_step(tick,x)
        s=self.sim
        if (self.issued_notice or x['tool']!='place_on_support' or not s.stages or
                s.stages[-1]['label']!='carry' or self.channel.has_pending()):
            return
        stage=s.stages[-1]
        if s.d.time+1e-10<stage['initial_time']+self.timeline.period:
            return
        self.issued_notice=True
        kind=self.actor.carry_input
        msg=TEXT[kind]
        identity={k:x[k] for k in ('cid','turn','attempt','operation')}
        if kind=='redirect_carry':
            self.channel.push_steering(msg,**identity)
        else:
            self.notices.append(msg)
        self.emit('carry_input',**identity,tick=tick,kind=kind,message=msg,state=pose(s.d),
                  period_s=self.timeline.period,slide_command_m=float(s.d.ctrl[15]))


def bind(build,fixture):
    kind=LIVE_CARRY.get(fixture,fixture)
    if fixture not in CARRY_INPUTS or kind not in TEXT:
        raise ValueError('carry fixture')
    runtime=CarryCell
    if fixture in LIVE_CARRY:
        from .idle_clock import LiveCell
        runtime=LiveCell
    class Body(AtCarryBoundary,build.sim_class):
        pass
    class Pilot(build):
        runtime_class=runtime
        sim_class=Body
        carry_input=kind

        def call(self,s,name,args,events):
            value=super().call(s,name,args,events)
            if fixture in LIVE_CARRY and name=='get_robot_snapshot' and value.get('snapshot_id'):
                return self.runtime.stream.idle_clock.observed(value)
            return value
    return Pilot
