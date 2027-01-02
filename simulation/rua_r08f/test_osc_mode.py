from types import SimpleNamespace
from unittest import TestCase
import numpy as np
from .osc_mode import applies, full_step


class Controller:
    uncoupling=True
    use_delta=True
    value=np.array([-2.,.5])

    def run_controller(self):
        return self.value


class TestMode(TestCase):
    def test_only_paced_ordinary_lower(self):
        lower=dict(xyz=[0.,0.,.02],quat=[1.,0.,0.,0.],until_support=True)
        def check(cmd,action='carry',paced=True,pulse=False):
            return applies(action,cmd,paced=paced,pulse=pulse)
        self.assertTrue(check(lower))
        self.assertFalse(check(lower,'move'))
        self.assertFalse(check(lower,paced=False))
        self.assertFalse(check(lower,pulse=True))
        self.assertFalse(check(dict(lower,motion_criteria={})))
        self.assertFalse(check(dict(lower,until_support=False)))

    def test_native_limits_and_cleanup(self):
        c=Controller()
        arm=SimpleNamespace(controller=c,torque_limits=(-np.ones(2),np.ones(2)))
        def step(action):
            self.assertFalse(c.uncoupling)
            self.assertIs(c.run_controller(),c.value)
            if action[-1]<0:raise RuntimeError('stop')
        a=full_step(arm,step,np.zeros(7))
        self.assertEqual(a['clipped_by_joint'],[1,0])
        self.assertEqual(a['peak_requested_ratio'],2.)
        self.assertTrue(c.uncoupling)
        self.assertNotIn('run_controller',vars(c))
        with self.assertRaisesRegex(RuntimeError,'stop'):
            full_step(arm,step,np.r_[np.zeros(6),-1.])
        self.assertTrue(c.uncoupling)
        self.assertNotIn('run_controller',vars(c))
        with self.assertRaises(ValueError):
            full_step(arm,step,np.ones(7))
