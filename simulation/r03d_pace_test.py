import unittest
import numpy as np
from r03d_support import pace,validate_config

class Pace(unittest.TestCase):
    def test_scale(self):
        for v in (np.zeros(3),np.array([0.,.2,-.1]),np.array([.1,-.3,-.53])):
            w=pace(v)
            np.testing.assert_allclose(np.cross(v,w),0,atol=1e-15)
            self.assertLessEqual(abs(w).max(),.24+1e-15)
            if abs(v).max()<=.24:np.testing.assert_array_equal(w,v)
    def test_profile(self):
        c=dict(fixture14=4102,initial=0,r02_hand=True,r03=True,r03d_close='measured',r03d_support='table_paced')
        validate_config(c)
        with self.assertRaises(ValueError):validate_config(dict(c,initial=1))
