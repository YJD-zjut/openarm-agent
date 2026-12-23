import unittest
import numpy as np
from rua_r05.observed_sweep import intervals

class Sweeps(unittest.TestCase):
    def test_downward_partial_interval_and_pure_inputs(self):
        a=np.array([[0.,0.,2.],[1.,1.,3.]])
        b=np.array([[.5,.5,0.],[1.5,1.5,1.]])
        frozen=a.copy()
        self.assertEqual(intervals(a,b,[0,0,-4])['overlap_interval'],[.25,.75])
        np.testing.assert_array_equal(a,frozen)
        self.assertIsNone(intervals(a,b,[0,0,0])['overlap_interval'])
        self.assertIsNone(intervals(a,b+[5,0,0],[0,0,-4])['overlap_interval'])
    def test_unknown_inputs_rejected_and_touch_retained(self):
        a=np.array([[0.,0.,0.],[1.,1.,1.]])
        self.assertEqual(intervals(a,a+[1,0,0],[0,0,0])['overlap_interval'],[0.,1.])
        for b in ([],[[float('nan'),0,0]],[1,2,3]):
            with self.assertRaises(ValueError):intervals(a,b,[0,0,0])
        with self.assertRaises(ValueError):intervals(a,a,[0,0,float('inf')])
