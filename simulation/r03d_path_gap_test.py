import unittest
import numpy as np
from r03d_path_gap import intervals

class Check(unittest.TestCase):
    def test_boundaries(self):
        r=dict(palm=0,finger=0,self_contact=False)
        states=[r,r,r,r,dict(r,palm=3),r]
        paths=[[0,0,i] for i in range(6)]
        fk=lambda x:(x,None)
        result=intervals(states,paths,[None,0,2,6,5,0],fk)
        self.assertEqual([(s['start'],s['end']) for s in result['spans']],[(0,0),(1,1),(2,3),(4,4),(5,5)])
        self.assertTrue(result['spans'][3]['flags'][1])
        self.assertEqual(result['spans'][2]['last_m'],paths[3])
        with self.assertRaises(ValueError):intervals(states,paths,[],fk)
