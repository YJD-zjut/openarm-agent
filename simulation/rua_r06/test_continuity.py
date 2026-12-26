import unittest
from rua_r06.continuity_score import intervals
from r01_a11_score import SIDE


class HoldingWindows(unittest.TestCase):
    def row(self,t,held):
        fingers=[(a,19,True) for a in SIDE] if held else []
        return dict(time=t,fingers=fingers,objects={'19':dict(links=[] if held else [1],clearance=.04)})
    def test_interruption_and_duplicate_boundary_not_accumulated(self):
        rows=[self.row(t,h) for t,h in [(0,False),(.1,True),(.2,True),(.2,True),(.3,False),(.4,True),(.5,True)]]
        spans=intervals(rows)
        self.assertEqual(len(spans),2)
        self.assertAlmostEqual(spans[0]['duration_s'],.1)
        self.assertAlmostEqual(spans[1]['duration_s'],.1)
    def test_height_is_not_opposed_free_contact(self):
        r=self.row(0,True);r['objects']['19']['links']=[1]
        self.assertEqual(intervals([r]),[])
        r['objects']['19'].update(links=[],clearance=.02)
        self.assertEqual(intervals([r]),[])
