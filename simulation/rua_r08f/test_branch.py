"""Diagnostic selector and normalization tests, without advancing physics."""
from types import SimpleNamespace
import unittest
import numpy as np
from unittest.mock import Mock
from .tracking import matches,command,prepare,Segment,PROFILE


class JointChecks(unittest.TestCase):
    def test_saturation(self):
        q=np.array([.01,-.05,0.,.04,-.01,0.,.09])
        a=command(np.zeros(7),q,.05)
        np.testing.assert_allclose(a,q/.09)
        np.testing.assert_allclose(command(q,q+.01,.05),np.full(7,.2))
        for q0,goal,span in ((q,q[:6],.05),(q,q+np.nan,.05),(q,q,0)):
            with self.assertRaises((ValueError,RuntimeError)):
                command(q0,goal,span)
        from rua_r06.signal import PROFILES
        self.assertEqual(PROFILES[PROFILE],PROFILES[('--r06-steady',)])

    def test_binding(self):
        w=dict(xyz=[.2,.1,.1],quat=[1.,0.,0.,0.])
        self.assertTrue(matches(dict(w,quat=[-1.,0.,0.,0.]),w))
        for other in (dict(w,xyz=[.3,.1,.1]),dict(w,until_support=True),
                      dict(w,quat=[0,1.,0,0]),dict(w,watch_pixel=1)):
            self.assertFalse(matches(other,w))
        s=SimpleNamespace(op=9)
        self.assertIsNone(prepare(None,None,s,10,w,'move',-1,False))
        s.op=10
        s.key=('x','r')
        for kind,g,pulse in [('carry',1,False),('move',1,False),('move',-1,True)]:
            with self.assertRaises(RuntimeError):
                prepare(None,None,s,263,w,kind,g,pulse)

    def test_actuation_exception_restores_controller(self):
        s=object.__new__(Segment)
        r=s.robot=SimpleNamespace(controller='OSC',action_dim=8,recent_actions='old')
        s.env=SimpleNamespace(env=SimpleNamespace(action_dim=8,_action_dim=7))
        s.goal=np.zeros(7)
        s.scope=SimpleNamespace(d=SimpleNamespace(qpos=np.zeros(7)))
        s.span=.05
        s.ctrl='candidate'
        s.buffer='new'
        step=Mock(side_effect=RuntimeError('simulated'))
        with self.assertRaisesRegex(RuntimeError,'simulated'):
            s.advance(step,-1)
        self.assertEqual((r.controller,r.recent_actions,s.env.env._action_dim),('OSC','old',7))
        self.assertEqual(step.call_count,1)
        np.testing.assert_equal(step.call_args.args[0],np.r_[np.zeros(7),-1.])

    def test_pinned_first_empty_pose_is_not_default(self):
        from .tracking import WRIST,SOURCES
        from rua_r06.signal import PROFILES
        self.assertEqual(PROFILES[WRIST],'steady')
        self.assertNotIn(('--r08f-f014-joint',),PROFILES)
        self.assertNotEqual(WRIST,PROFILE)
        self.assertEqual(SOURCES['R08Z'][2:],(1,10))
        s=SimpleNamespace(op=1,key=None)
        self.assertIsNone(prepare(None,None,s,10,{},'move',-1,False))
        with self.assertRaises(RuntimeError):
            prepare(None,None,s,10,{},'move',-1,False,'R08Z')
