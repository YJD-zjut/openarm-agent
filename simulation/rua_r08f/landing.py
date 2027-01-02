"""Destination change during a real, checked carry. No synthetic user message."""
from time import monotonic_ns
from rua_r08m.foundation.signals import exposure
from .carry_change import AtCarryBoundary,SURFACE_STOP,AREA_STOP
from .idle_clock import LiveCell
from .landing_view import LandingView
from .follow import pixels
from .fixtures import CROSSING,AREA_CROSSING,JOURNAL_CROSSING,COORDINATED,LEVEL,DEPTH,OPTIONS,SPAN,HEIGHT,WAIT,RAMP,SERVO
from .impulse import during_transfer


class LandingCell(LiveCell):
    def superseded_reason(self):
        p=self.channel.peek()
        if p and p.kind=='landing_changed':return p.message
        return super().superseded_reason()

    def input_on_step(self,tick,x):
        self.resume_on_step(tick,x)
        s=self.sim
        if (x['tool']!='place_on_support' or not s.stages or s.locked or self.channel.has_pending()
                or s.stages[-1]['label']!='carry' or 'attempt' not in x):
            return
        stage=s.stages[-1]
        t=float(s.d.time)
        if t+1e-10<x.get('next_landing',stage['initial_time']+self.timeline.period):
            return
        x['next_landing']=t+self.timeline.period
        at=monotonic_ns()
        args=x['args']
        sid=args['snapshot_id']
        if (s.snap!=sid or s.ops[-1]['observation_before']!=sid or s.ops[-1]['attempt_id']!=x['attempt']
                or s.ops[-1]['intent']!=args or x['start_s']!=stage['initial_time']):
            raise RuntimeError('unbound landing command')
        if self.landing_attempt!=x['attempt']:
            self.landing_attempt=x['attempt']
            args0=(s.frames['d415'],sid,x['start_s'],stage['initial_tcp'],[args['x_m'],args['y_m']])
            if self.actor.landing_area:
                from .landing_area import LandingArea
                self.watch=LandingArea(*args0,stage['nominal_tcp'])
                if self.actor.landing_depth:
                    self.depth=s.depth_watch(self.watch,stage)
                if self.actor.scene_history:
                    from .scene_history import History
                    self.watch.history=History(self.watch,args0[0],x['start_s'],
                                               report_tracks=self.actor.report_tracks)
            else:
                self.watch=LandingView(*args0)
        if self.samples and abs(self.samples[-1]['sim_s']-t)<1e-7:
            key=self.samples[-1]['evidence_id']
            shared=True
        else:
            meta,_=exposure(s,x['cid'],x['attempt'],'carry',cameras=('d415',))
            key=meta['public']['evidence_id']
            shared=False
        frame,meta=pixels(s.run,key)
        pub=meta['public']
        if (pub['attempt_id']!=x['attempt'] or pub['operation']!=x['operation']
                or meta['call_id']!=x['cid'] or abs(pub['sim_s']-t)>1e-7 or pub['phase']!='carry'):
            raise RuntimeError('unbound landing exposure')
        record=self.watch.observe(frame,key,pub['sim_s'],meta['T_base_tcp'])
        if self.actor.landing_depth:
            from .landing_depth import supplement
            supplement(record,self.depth,frame,meta['T_base_tcp'])
        self.emit('landing_sample',turn=x['turn'],cid=x['cid'],attempt=x['attempt'],
                  shared=shared,read_ns=at,sampled_ns=meta['sampled_ns'],
                  published_ns=meta['published_ns'],sample=record)
        if record['status'] in ('new_surface_at_point','new_surface_in_landing_area'):
            msg=AREA_STOP if self.actor.landing_area else SURFACE_STOP
            self.channel.push_reflex('landing_changed',msg,turn=x['turn'],cid=x['cid'],
                attempt=x['attempt'],operation=x['operation'],evidence_id=key)
            s.landing_event=dict(attempt=x['attempt'],record=record)

    landing_attempt=None


def bind(build,fixture):
    class Body(AtCarryBoundary,build.sim_class):
        landing_event=None

    base=Body
    if fixture in COORDINATED:
        from .finger_sweep import ClosingPreview
        class Coordinated(ClosingPreview,Body):
            alignment_profile='observed'
        base=Coordinated

    if fixture in DEPTH:
        from .landing_depth import WristRegion
        class Depth(WristRegion,base):
            pass
        base=Depth

    if fixture in RAMP:
        from .jaw_descent import MeasuredDescent
        class Ramp(MeasuredDescent,base):
            pass
        base=Ramp

    if fixture in SERVO:
        from .lower_timing import LowerTiming
        from .solve_capture import SolvePipe
        class Servo(LowerTiming,base):
            lower_timing='checked'
            solve_recorder=SolvePipe
            record_requested_arm=True
        base=Servo

    class Pilot(build):
        runtime_class=LandingCell
        landing_area=fixture in AREA_CROSSING
        landing_depth=fixture in DEPTH
        landing_options=fixture in OPTIONS
        surface_span=fixture in SPAN
        height_view=fixture in HEIGHT
        snapshot_wait=fixture in WAIT
        scene_history=fixture in JOURNAL_CROSSING
        level_sampling=fixture in LEVEL
        report_tracks=fixture in LEVEL
        sim_class=during_transfer(base,CROSSING[fixture])

        def call(self,s,name,args,events):
            if self.snapshot_wait:
                v=self.runtime.stream.idle_clock.dispatch(s,name,args,events,super().call)
            else:
                v=super().call(s,name,args,events)
            if name=='get_robot_snapshot' and v.get('snapshot_id'):
                return self.runtime.stream.idle_clock.observed(v)
            if (name=='place_on_support' and v.get('reason') in (SURFACE_STOP,AREA_STOP) and s.landing_event
                    and s.landing_event['attempt']==v.get('attempt_id')):
                r=s.landing_event['record']
                if r.get('partial_depth'):
                    from .landing_depth import observation
                    return dict(v,landing_observation=observation(r))
                scope=('An observed surface overlaps the projected carried top at the planned destination. '
                       if self.landing_area else 'A surface was observed over the requested point during carry. ')
                return dict(v,landing_observation=dict(camera='d415',historical=True,
                    scope=scope+'Identity, current location, grasp and support are unconfirmed.',
                    **{k:r[k] for k in ('anchor','evidence_id','sim_s','base_xy_m','observed_top_m',
                                        'observed_span_m','edge_mm','grid_mm','shared_cells',
                                        'interior_cells') if k in r}))
            return v
    return Pilot
