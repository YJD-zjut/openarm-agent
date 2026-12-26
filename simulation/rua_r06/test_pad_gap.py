import unittest
import numpy as np
from rua_r06.pad_gap import lower


class Gap(unittest.TestCase):
    def test_oriented_box(self):
        a=np.sqrt(.5)
        actual=lower([[0,4,0],[0,2,0]],[0,0,0],[a,0,0,a],[2,1,1],.5)
        np.testing.assert_allclose(actual,[1.5,-.5])
