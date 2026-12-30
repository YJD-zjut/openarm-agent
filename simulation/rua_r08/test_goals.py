import unittest
import math
from rua_r08.goals import relative

class TestBounds(unittest.TestCase):
    def test_rotated(self):
        one=dict(xyz=[.1,.1,.026],quat=[1,0,0,0])
        two=dict(xyz=[.1,0,.025],quat=[1,0,0,0])
        row=dict(objects={'19':one,'21':two})
        sizes=[[.078,.049,.052],[.050]*3]
        self.assertAlmostEqual(relative(row,sizes)['slot19_low_y_minus_slot21_high_y_m'],.0505)
        one['quat']=[math.sqrt(.5),0,0,math.sqrt(.5)]
        self.assertAlmostEqual(relative(row,sizes)['slot19_low_y_minus_slot21_high_y_m'],.036)
        one['xyz'][1]=.03
        self.assertLess(relative(row,sizes)['slot19_low_y_minus_slot21_high_y_m'],0)
