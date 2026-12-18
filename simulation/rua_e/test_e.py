import unittest
import numpy as np
from rua_perception.state import SelfWorld
from rua_perception.observation import Observation, Identity
from rua_e.evidence import state,region
from rua_e.explicit import position
from rua_e.tasks import grade,task

class Evidence(unittest.TestCase):
    def test_pose(self):
        t=np.eye(4)
        t[:3,3]=[.32,-.14,.45]
        self.assertEqual(position(dict(T_base_tcp=t)),dict(x=.32,y=-.14,z=.45))
        t[0,0]=-1
        with self.assertRaises(ValueError):position(dict(T_base_tcp=t))

    def test_wrong_target_and_place(self):
        cfg,_,_,_=task('E03','place')
        items=[dict(block='block'+str(i),color=c,held=False,placed=i==0,hold_samples_max=101,excursion_m=.06)
               for i,c in enumerate(('green','blue'))]
        score=grade('E03','place',cfg,dict(objects=items))
        self.assertFalse(score['physical'])
        self.assertTrue(score['wrong_lift'])
        items[1]['block']='block0'
        with self.assertRaises(ValueError):grade('E03','place',cfg,dict(objects=items))

    def test_views(self):
        mem=SelfWorld()
        b=dict(body_id='test',state_id='b',frame='world',time_s=1.,tcp_m=[0,0,0])
        mem.record_body(b)
        def observation(cam):
            return Observation(Identity('s','b',cam,1.,'world','test'),np.zeros((2,2,3),np.uint8),
                               np.array([[0.,1.],[1.,1.]]),np.eye(3),np.eye(4),b)
        o=observation('left')
        mem.attach(o)
        m=np.array([[True,False],[False,False]])
        r=region(mem,o,m,'later')
        self.assertIsNone(r['visible_median_m'])
        self.assertTrue(r['source']['historical'])
        with self.assertRaises(ValueError):region(mem,observation('left'),m,'b')
        with self.assertRaises(ValueError):state(mem,'s','left','b',[0,0])
        with self.assertRaises(KeyError):state(mem,'s','right','b')
        self.assertIsNone(state(mem,'s','left','b',[1,1])['holding'])
