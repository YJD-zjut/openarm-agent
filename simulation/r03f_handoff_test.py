import unittest
from types import SimpleNamespace
import numpy as np
from r03f_damping import handoff,response

class TestHandoff(unittest.TestCase):
    def test_endpoint(self):
        k=np.array([100.,150.,180.])
        model=SimpleNamespace(kp=k,kd=2*np.sqrt(k),input_min=-1,input_max=1,
                              output_min=[-.05]*3,output_max=[.05]*3)
        v=np.array([.035,-.025,.01])
        d=np.array([.0001,0.,0.])
        a,b,c,f,s=response(model,.05,v)
        for n in [2,1]:
            u=handoff(model,.05,v,d,n)*s
            d,v=d-a*u-b*v,f*u+c*v
        np.testing.assert_allclose([d,v],0,atol=1e-14)
        with self.assertRaises(ValueError):handoff(model,.05,v,d,3)
        self.assertLessEqual(max(abs(handoff(model,.05,v+10,d,2))),.53)
        model.kd*=2
        with self.assertRaises(ValueError):handoff(model,.05,v,d,2)
