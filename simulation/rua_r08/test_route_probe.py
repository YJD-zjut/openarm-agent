import json
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import TestCase
import numpy as np
from unittest.mock import patch
from scipy.spatial.transform import Rotation
from rua_r08.route_probe import waypoints

class Kinematics:
    def __init__(self,_):self.d=NS(qpos=np.zeros(9))
    def reset(self,_):pass
    def fk(self,q):return q[:3]**2,Rotation.identity()
    def ik(self,seed,t):return np.ones(7),0.,0.

class TestProbe(TestCase):
    @patch('rua_r08.route_probe.Static',Kinematics)
    def test_same_end_different_path(self):
        g=dict(xyz=[1,1,1],quat=[0,0,0,1])
        s=NS(arm=NS(run=Path('.'),data={'arm_q':np.zeros(7)}))
        for mode in ('tcp','joint'):
            w=list(waypoints(s,g,np.ones(7),mode))
            self.assertEqual(len(w),4)
            self.assertAlmostEqual(w[0]['xyz_m'][0],.2 if mode=='tcp' else .04)
            self.assertEqual(w[-1]['orientation']['quat_xyzw'],[0,0,0,1])
        self.assertEqual(g['xyz'],[1,1,1])
