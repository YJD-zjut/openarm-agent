from types import SimpleNamespace as NS
import unittest
import numpy as np
from r03d_aperture import aperture,PAD

class GapTest(unittest.TestCase):
    def test_faces(self):
        n=max(PAD)+1
        m=NS(geom_aabb=np.tile([0,0,0,.004,.008,.008],(n,1)))
        d=NS(geom_xmat=np.tile(np.eye(3).ravel(),(n,1)),geom_xpos=np.zeros((n,3)))
        d.geom_xpos[list(PAD),0]=[-.04,.04]
        p=np.array([[0,0,0],[.04,0,0],[0,.009,0],[0,0,-.01]])
        r=aperture(m,d,p)
        self.assertEqual(r['visible_samples'],1)
        self.assertAlmostEqual(r['gap_m'],.072)
        d.geom_xpos[PAD[1]]=d.geom_xpos[PAD[0]]
        self.assertIsNone(aperture(m,d,p))
