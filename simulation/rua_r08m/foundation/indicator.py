"""Controlled natural instruction, registered independently of the actor and of motion.

Run in an isolated simulator only. The event changes diffuse RGB at preset
simulation timestamps, never a body pose, permission, step count or depth.
"""
import argparse
import json
from backend import put
from rua_r06m.continuation import build_client, run
from .pilot import Body, Pilot, library

TASK=('Park your empty right hand a little higher than its starting position, '
      'shifted toward negative Base Y from that start. The cube is a signal lamp. '
      'If the cube ever appears red while you work, the requested parking side '
      'changes to positive Base Y from the start instead. Leave the objects untouched. '
      'Report what you observed and actually achieved, including any uncertainty.')
WINDOW=(.60,1.075)
CASES=('steady','pulse','unrelated')


class SignalMaterial:
    def _integrate(self):
        # Integrate the inherited guarded body unchanged. The older R04
        # ordinary case does not change the appearance. Independent clock.
        if hasattr(self,'indicator'):
            lo,hi=self.indicator_interval
            active=lo-1e-9<=self.d.time<hi-1e-9
            if active!=self.shown:
                self.shown=active
                colour=self.m.geom(self.indicator).rgba
                before=colour.copy()
                if active:
                    self.initial_colour=before
                    if self.switch_on:
                        colour[:3]=[.89,.045,.025]
                else:
                    colour[:]=self.initial_colour
                with (self.run/'indicator.jsonl').open('a') as f:
                    print(json.dumps(dict(sim_s=self.d.time,prior=before.tolist(),
                                          current=colour.tolist(),show=active)),file=f)
        return super()._integrate()


class SignalSetup:

    def started(self,s):
        super().started(s)
        assert not s.optical_change
        s.indicator_interval=getattr(self,"signal_window",WINDOW)
        s.shown=False
        s.switch_on=self.case!='steady'
        s.indicator='block0' if self.case=='unrelated' else 'block1'
        put(s.run/'fixture_config.json',dict(case=self.case,geom=s.indicator,interval_s=s.indicator_interval,
            at_start_s=s.d.time,default_feedback=self.initial_feedback,
            source='RGB material only. No indicator metadata in model input.'))


class Scene(SignalMaterial, Body):
    pass


class Fixture(SignalSetup, Pilot):
    sim_class=Scene


if __name__=='__main__':
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument('tag')
    parser.add_argument('--case',choices=CASES,required=True)
    parser.add_argument('--feedback',choices=['visual','live','end','samples','serial'],default='visual')
    parser.add_argument('--vlm-port',type=int,required=True)
    parser.add_argument('--semantic-port',type=int,required=True)
    parser.add_argument('--deployment-file',required=True)
    parser.add_argument('--request-journal',required=True)
    parser.add_argument('--stream',action='store_true')
    a=parser.parse_args()
    library()
    from .profile import configure
    cls=configure(Fixture,observations='stream',history='compact') if a.stream else Fixture
    actor=cls(task=TASK,semantic_port=a.semantic_port)
    actor.case=a.case
    actor.initial_feedback=a.feedback
    client=build_client(a.tag,a.vlm_port,a.deployment_file,a.request_journal)
    print(run(a.tag,model=client,effort='low',limit=None,experiment=actor))
