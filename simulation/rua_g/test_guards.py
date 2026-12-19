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
