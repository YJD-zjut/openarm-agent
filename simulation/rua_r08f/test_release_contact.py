"""Counterexamples to blanket permission. No integration, hardware or model."""
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import numpy as np

from plan import PADS
from .release_contact import PostRelease,verdict,SPAN
from .retreat import hand_relative
from .axis_timing import profile
from rua_r08m.free_sweep import default_body


class TestContact(TestCase):
    def setUp(self):
        self.ok=dict(sides=1,support_N=.55,force_N=.8,force_limit_N=1.375,
                  energy_J=.0001,energy_limit_J=.0027,min_gap_m=-.00007,max_shift_m=.001,
                  open=True,retreat=True)
        self.review=r=object.__new__(PostRelease)
        r.name='block0'
        r.touched=False
        r.report=dict(samples=0,contact_samples=0,events=[],failure=None)
        r.at=.5
        r.tau=.02
        r.index=1
        r.attempt='new'
        r.valid=True
        self.s=NS(ops=[dict(tool='place_on_support',attempt_id='new')],locked=False,
                  stages=[dict(label='release',finished_time=.5),
                          dict(label='withdraw_vertical',initial_time=.5,duration_ms=650)],
                  planner=NS(allowed=None,payload=None),d=NS(time=.6))
        self.bad=[('block0',sorted(PADS)[0],-.00007)]

    def test_opt_in_and_no_other_contact_flags(self):
        from .desktop import local_actor
        from .release_contact import ContactReview
        from .retreat import HandExit
        from .fixtures import PAIRS
        for key in ['ordinary','reframe','depart',*PAIRS]:
            a=local_actor('samples','receipts','seeded',key,workspace='coder')
            a.setup()
            for cls in [ContactReview,HandExit]:
                self.assertEqual(issubclass(a.sim_class,cls),key in PAIRS)
            method,=[m['function'] for m in a.methods if m['function']['name']=='place_on_support']
            self.assertNotIn('guard',method['parameters']['properties'])

    def test_force_brief_loss_pinch_and_motion(self):
        for k,v in [('open',False),('retreat',False),('force_N',2.),('force_N',float('nan')),
                    ('support_N',0.),('sides',2),('energy_J',.04),('min_gap_m',-.002),
                    ('max_shift_m',SPAN+.0001)]:
            with self.subTest(key=k,value=v):
                self.assertTrue(verdict(dict(self.ok,**{k:v})))
        self.assertIsNone(verdict(self.ok))

    def test_foreign_alone_or_simultaneous(self):
        for other in [('block1',sorted(PADS)[0],0.),('block0','palm',0.),
                      ('left_hand','right_hand',0.)]:
            for bad in ([other],self.bad+[other]):
                with patch.object(self.review,'assess') as call:
                    self.assertTrue(self.review.stop(self.s,bad))
                    call.assert_not_called()

    def test_no_new_lease(self):
        for patch_data in (dict(locked=True),dict(ops=[dict(attempt_id='old')]),
                           dict(planner=NS(allowed='block0')),dict(planner=NS(allowed=None,payload='loaded')),
                           dict(stages=[self.s.stages[0],dict(label='close')])):
            with patch.dict(vars(self.s),patch_data):
                self.assertTrue(self.review.stop(self.s,self.bad))

    def test_reassess_after_contact_and_fail_closed(self):
        with patch.object(self.review,'assess',side_effect=[self.ok,dict(self.ok,sides=0,support_N=0.)]):
            self.assertFalse(self.review.stop(self.s,self.bad))
            self.assertTrue(self.review.stop(self.s,[]))
        self.assertEqual(self.review.report['failure'],'unsupported')
        with patch.object(self.review,'assess',side_effect=ValueError):
            self.assertTrue(self.review.stop(self.s,self.bad))

    def test_still_touching_at_handoff(self):
        self.s.d.time=1.6
        with patch.object(self.review,'assess',return_value=self.ok):
            self.assertTrue(self.review.stop(self.s,self.bad))
        self.assertEqual(self.review.report['failure'],'separation_unconfirmed')

    def test_balanced_follows_registered_duration_and_slope(self):
        m=default_body()
        u,a=profile(m,650,'uniform')
        v,b=profile(m,650,'matched')
        w,c=profile(m,650,'balanced')
        self.assertEqual(w.shape,u.shape)
        np.testing.assert_array_equal(np.array(b['offset_ms'])//2,c['offset_ms'])
        self.assertLessEqual(np.max(np.diff(w,axis=0)),np.max(np.diff(v,axis=0)))
        lo=np.eye(4)
        with self.assertRaises(ValueError):
            hand_relative(lo,.04)
        lo[:3,:3]=np.array([[.8,0,.6],[0,-1,0],[.6,0,-.8]])
        mid=hand_relative(lo,.04)
        np.testing.assert_allclose(mid[:3,3],[-.03,0,.04])
        np.testing.assert_array_equal(mid[:3,:3],lo[:3,:3])
