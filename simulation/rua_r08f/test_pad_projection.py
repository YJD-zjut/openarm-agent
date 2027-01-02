import unittest
import numpy as np
from .pad_projection import corridor,describe


class TestPadDepth(unittest.TestCase):
    def setUp(self):
        self.half=np.array([.008,.034,.008])
        self.hand=np.array([0.,0.,-.09])
        self.cloud=np.array([[0.,0.,.013],[0.,.04,-.055],[0.,0.,-.12],[.009,0.,-.024]])

    def test_frame_and_occlusion(self):
        # Points beside the pad strip or behind the palm cannot set the depth.
        z=np.zeros(3)
        v=corridor(z,np.eye(3),self.half,self.hand,self.cloud)
        self.assertEqual((v['visible'],v['in_gap']),(1,0))
        self.assertAlmostEqual(v['past_mm'],-5.)
        r=np.array([[0.,1.,0.],[0.,0.,1.],[1.,0.,0.]])
        t=np.array([-.21,.15,.35])
        u=corridor(t,r,self.half,r@self.hand+t,self.cloud@r.T+t)
        self.assertAlmostEqual(u['past_mm'],v['past_mm'])
        self.assertEqual(u['visible'],1)
        v=corridor(z,np.eye(3),self.half,self.hand,self.cloud[1:])
        self.assertIsNone(v['past_mm'])
        self.assertIsNone(describe(dict(cameras={'c':v},pad_depth_mm=16))['edge_past_visible_mm']['c'])

    def test_depth_and_count_independent(self):
        v=corridor(np.zeros(3),np.eye(3),self.half,self.hand,
                   np.array([[0.,0.,-.012],[0.,.018,.002]]))
        self.assertEqual(v['in_gap'],1)
        self.assertAlmostEqual(v['past_mm'],20.)
        with self.assertRaises(ValueError):
            corridor(np.zeros(3),np.eye(3),self.half,self.hand,np.full((1,3),np.nan))
