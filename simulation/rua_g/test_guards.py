"""Real guard branches on synthetic inputs. No dynamics or hardware."""
from unittest import TestCase
from unittest.mock import patch, Mock
from types import SimpleNamespace as NS
import numpy as np
from general09 import Body
from backend import Sim, PADS
from rua_g.geometry import patch_width, box_query, inspect, axes


class Checks(TestCase):
    def test_width(self):
        item=dict(yaw=np.pi/4,span=[.076,.047],height=.052,edge=False)
        self.assertAlmostEqual(patch_width(item,axes[:,0]),.123/np.sqrt(2))
        self.assertIn(90,Body.orientations(None,item))
        self.assertGreater(patch_width(item,axes[:,0]),.078)
        with self.assertRaises(ValueError):
            box_query(dict(item,edge=True),np.eye(4),config={})

    def test_nearest(self):
        s=NS(latest=np.zeros(3),planner=NS(allowed=None),layout={'a':0,'b':3},
             d=NS(qpos=np.array([.017,0,0,.016,0,0])))
        Body.arm_contact(s)
        self.assertEqual(s.planner.allowed,'b')
        s.d.qpos[0]=.016
        s.planner.allowed=None
        with self.assertRaisesRegex(ValueError,'association_uncertain'):
            Body.arm_contact(s)

    def test_release(self):
        for contact in (PADS,{'front_table'},PADS|{'front_table'}):
            s=NS(touch=lambda:contact,planner=NS(payload=True,support=True,allowed='block0'),
                 d=NS(ctrl=np.zeros(16)),move=Mock())
            if contact==PADS|{'front_table'}:
                Sim.release(s)
                s.move.assert_called_once()
            else:
                with self.assertRaisesRegex(ValueError,'release_interlock'):
                    Sim.release(s)
                s.move.assert_not_called()

    @patch('backend.mj.mj_forward')
    @patch('backend.fk',return_value=np.eye(4))
    @patch('backend.collisions',return_value=[])
    def test_load(self,*mocks):
        for slip,lost,contacts,stop in [(.005,0,PADS,False),(.005001,0,PADS,True),
                (0.,7,set(),False),(0.,8,set(),True),(0.,0,PADS|{'front_table'},True)]:
            s=NS(locked=False,lost=lost,d=NS(time=.001,qpos=np.array([slip,0,0]),contact=[]),
                 m=None,_integrate=lambda:None,touch=lambda:contacts,
                 planner=NS(payload=(0,np.eye(4)),support=False,allowed='block0'))
            if stop:
                with self.assertRaisesRegex(ValueError,'load_guard_stop'):
                    Sim.step(s,1)
            else:
                Sim.step(s,1)
            self.assertEqual(s.locked,stop)

    def test_read_only(self):
        from rua_g.queries import Queries
        from jsonschema import validate
        import json
        e=Queries('E05','place')
        spec=e.setup()[1][-1]['function']
        patch=dict(yaw=0,span=[.020,.085],height=.041,edge=False,top=[.3,0,.3])
        state=NS(snap='id',stamp='id',views={'d415':[patch]})
        a=dict(snapshot_id='id',camera='d415',index=0,closing_base=[0,-1,0],depth_below_top_m=.01)
        validate(a,spec['parameters'])
        r=e.call(state,spec['name'],a,{})
        self.assertFalse(r['execution_authorized'])
        self.assertIsNone(r['full_width_m'])
        self.assertNotIn('R_base_tcp',r)
        self.assertEqual(r['top_projection_m'],abs(axes[1,0])*.020+abs(axes[1,1])*.085)
        with self.assertRaises(ValueError):
            Body.orientations(None,patch)
        r=e.call(state,spec['name'],dict(a,approach_base=[1,0,-1]),{})
        self.assertAlmostEqual(np.linalg.det(r['R_base_tcp']),1.)
        json.dumps(r,allow_nan=False)
        for bad in [dict(snapshot_id='old'),dict(index=-1),dict(approach_base=[0,1,0]),
                    dict(closing_base=[0]*3),dict(depth_below_top_m=.042)]:
            with self.assertRaises(ValueError):
                e.call(state,spec['name'],dict(a,**bad),{})
