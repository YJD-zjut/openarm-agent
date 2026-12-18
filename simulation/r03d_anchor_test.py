import unittest
import numpy as np
from r03d_anchor import enabled,close
from servo13 import Servo

class Anchor(unittest.TestCase):
    def test_scope(self):
        c=dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured')
        self.assertTrue(enabled(c,True,True,375,0))
        for args in [(c,False,True,375,0),(c,True,True,375,1),(dict(c,fixture14=3302),True,True,375,0)]:
            with self.assertRaises(ValueError):enabled(*args)
    def test_feedback_and_stop(self):
        s=dict(eef=np.array([.1,.1,.2]),quat=[1.,0.,0.,0.])
        actions=[]
        def step(a):
            actions.append(a)
            s['eef'][0]+=.002
        close(lambda:s,step,Servo({}),0,0)
        self.assertEqual(len(actions),12)
        self.assertEqual(actions[0][0],0)
        self.assertLess(actions[1][0],0)
        self.assertTrue(all(a[6]==1 and np.max(abs(a[:3]))<=.53 for a in actions))
        def stop(a):
            step(a)
            raise ValueError('protected')
        with self.assertRaisesRegex(ValueError,'protected'):
            close(lambda:s,stop,Servo({}),0,0)
        self.assertEqual(len(actions),13)
