"""The fixture changes optical material and launch time only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from types import SimpleNamespace as NS
import unittest
import numpy as np
from rua_r08m.foundation.indicator import CASES, SignalSetup,SignalMaterial, WINDOW
from rua_r08m.foundation.native import Native
from rua_r08m.foundation.profile import EncoderBody
from .desktop import local_actor


class Indicator(unittest.TestCase):
    def test_agent_is_blind_to_treatment(self):
        raw=local_actor()
        for case in CASES:
            pilot=local_actor(fixture=case)
            ctrl=local_actor(fixture=case,defer_visual=True)
            self.assertTrue(issubclass(pilot.sim_class,EncoderBody))
            self.assertEqual(pilot.writes,raw.writes)
            self.assertEqual(pilot.system,raw.system)
            self.assertEqual(pilot.setup(),ctrl.setup())
            self.assertEqual(pilot.setup(),local_actor(fixture='pulse').setup())
            cfg,tools,task,budget=pilot.setup()
            self.assertEqual((cfg,tools),raw.setup()[:2])
            self.assertIn('initially blue cube',task)
            self.assertNotIn('block',task)
            self.assertIsNone(budget)
            self.assertNotIn('ContactClock',[t.__name__ for t in pilot.sim_class.__mro__])
            self.assertNotIn('segment_view',str(tools))
            self.assertTrue(Native.deferred(NS(mode='visual',actor=ctrl)))
            self.assertFalse(Native.deferred(NS(mode='visual',actor=pilot)))
            self.assertFalse(Native.deferred(NS(mode='live',actor=ctrl)))
            self.assertTrue(Native.deferred(NS(mode='serial',actor=ctrl)))
        with self.assertRaises(ValueError):
            local_actor('samples',defer_visual=True)
        with self.assertRaises(ValueError):
            local_actor(fixture='answer')

    def test_fixture_only_material(self):
        class Parent:
            def started(self,s): pass
            def _integrate(self):
                self.check.append((self.d.time,self.m.geom(self.indicator).rgba.copy()))

        class Body(SignalMaterial,Parent):
            pass
        class Setup(SignalSetup,Parent):
            initial_feedback='visual'

        for case,interval in [(c,w) for c in CASES for w in (WINDOW,(5.60,6.075))]:
            a=Setup()
            if interval!=WINDOW:
                a.signal_window=interval
            a.case=case
            s=Body()
            s.optical_change=False
            s.d=NS(time=.45)
            s.check=[]
            colors=dict(block0=NS(rgba=np.array([1,.85,.2,1])),
                        block1=NS(rgba=np.array([.3,.4,.75,1])))
            s.m=NS(geom=colors.__getitem__)
            initial={k:v.rgba.copy() for k,v in colors.items()}
            with TemporaryDirectory() as tmp:
                s.run=Path(tmp)
                a.started(s)
                self.assertEqual(s.indicator,'block0' if case=='unrelated' else 'block1')
                for t in (.45,*interval,interval[1]+1):
                    s.d.time=t
                    s._integrate()
                self.assertEqual([v[0] for v in s.check],[.45,*interval,interval[1]+1])
                for i,(_,c) in enumerate(s.check):
                    np.testing.assert_array_equal(c,initial[s.indicator] if i!=1 or case=='steady'
                                                  else [.89,.045,.025,1])
                for k,v in colors.items():
                    np.testing.assert_array_equal(v.rgba,initial[k])
                changes=[json.loads(l) for l in (s.run/'indicator.jsonl').read_text().splitlines()]
                self.assertEqual(tuple(v['sim_s'] for v in changes),interval)
