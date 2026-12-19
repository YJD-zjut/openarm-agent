import numpy as np
from unittest import TestCase
from rua_g2.clearance import box_bound
from rua_g2.load_review import evidence


class Evidence(TestCase):
    def test_nonpoint(self):
        self.assertEqual(box_bound(np.array([[-5.,0,0],[5.,0,0]]),np.ones(3)),0)
        self.assertEqual(box_bound(np.array([[3.,0,0],[5.,0,0]]),np.ones(3)),2)

    def test_relift(self):
        def row(i,z,role,force):
            return dict(solve_s=i/1000,post_s=(i+1)/1000,xyz_m=[0,0,z],
                        contacts=[dict(role=role,force_N=[0,0,force],on_target_normal=[0,0,1])])
        a=[row(0,0,'table',1),row(1,0,'hand',0),row(2,.01,'hand',1),
           row(3,.02,'hand',1),row(4,0,'table',1)]
        r=evidence(a)
        self.assertEqual(r['peak_above_start_mm'],20)
        self.assertEqual(r['rise_mm'],0)
        self.assertEqual(r['longest_hand_up_without_other_vertical_reaction'],2)
        self.assertEqual(r['any_pad_geometry'],3)
        with self.assertRaises(ValueError):
            evidence(a[:1]+a[2:])
