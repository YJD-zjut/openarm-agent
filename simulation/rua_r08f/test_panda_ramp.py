import unittest
from types import SimpleNamespace as NS
import numpy as np
from .panda_ramp import JawDrive,PositionRamp


class PandaGripper:
    actuators=['left','right']
    current_action=np.array([1.,-1.])
    dof=1
    speed=.01


class TestRamp(unittest.TestCase):
    def test_hold_and_reversal(self):
        r=PositionRamp(2.5,.0108)
        q=np.r_[np.zeros(7),.025,-.025]
        target=np.array([.04,-.04])
        values=[]
        for i in range(400):
            target,hit=r.apply(1,q,target,i%25)
            values.append(target[0])
            self.assertAlmostEqual(target[0],-target[1])
        self.assertTrue(hit)
        self.assertAlmostEqual(values[-1],.0142)
        self.assertTrue(np.allclose(values[-251:],.0142))
        opening,_=r.apply(-1,q,target,0)
        self.assertAlmostEqual(opening[0]-target[0],.0002)
        hold,_=r.apply(0,q,opening,1)
        np.testing.assert_array_equal(hold,opening)
        again,_=r.apply(1,q,hold,2)
        self.assertAlmostEqual(again[0],target[0])
        with self.assertRaises(ValueError):r.apply(1,q,opening,3)
        with self.assertRaises(ValueError):r.apply(1,q*np.nan,again,3)

    def test_interval_removed_even_on_fault(self):
        hand=PandaGripper()
        d=NS(qpos=np.r_[np.zeros(7),.025,-.025],ctrl=np.r_[np.zeros(7),.04,-.04])
        m=NS(actuator_name2id={'left':7,'right':8}.get,
             actuator_ctrlrange=np.array([[0.,0.]]*7+[[0.,.04],[-.04,0.]]),
             opt=NS(timestep=.002))
        r=JawDrive(NS(sim=NS(model=m,data=d),gripper=hand,_ref_gripper_joint_pos_indexes=[7,8]))
        self.assertEqual(r.advance([-1],lambda a:a),([-1],None))
        def step(a):
            for _ in range(25):
                u=hand.format_action(a)
                d.ctrl[7:9]=r.bias+r.scale*u
            return 3
        result,summary=r.advance([1],step)
        self.assertEqual(result,3)
        self.assertAlmostEqual(summary['end_target_m'],.035)
        self.assertNotIn('format_action',vars(hand))
        with self.assertRaises(ValueError):r.advance([-1],lambda a:None)
        self.assertNotIn('format_action',vars(hand))
        with self.assertRaises(RuntimeError):r.advance([-1],lambda a:(_ for _ in ()).throw(RuntimeError()))
        self.assertNotIn('format_action',vars(hand))
