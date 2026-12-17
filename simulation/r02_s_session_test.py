"""Protocol controls for opt-in semantics, without a plant or model."""
import unittest
from r02_s_session import Candidate,tools
from r01_api import resolve

class SessionTest(unittest.TestCase):
 def setUp(self):
  self.s=object.__new__(Candidate);self.s.snapshot=None;self.s.last_motion=None
  self.state=dict(status='confirmed',locked=False,id='x',eef=[0,0,.2],quat=[1,0,0,0],base_z=0.,surface=0.)
  self.args=dict(frame='world',xyz_m=[.01,0,.2],yaw_world_rad=0.)
 def test_precision_keeps_intent(self):
  c=dict(position_m=.001,rotation_rad=.045)
  t,cmd,n=self.s.prepare_motion('move',dict(self.args,motion_criteria=c),self.state)
  self.assertEqual(t['xyz'],resolve(self.args,self.state)['xyz'])
  self.assertEqual(cmd['motion_criteria'],c);self.assertEqual(n,54)
 def test_no_implicit_last_target(self):
  with self.assertRaises(ValueError):self.s.prepare_motion('maintain_pose',dict(reference='last_target',steps=12),self.state)
 def test_hold_reference_and_invalid_window(self):
  _,cmd,n=self.s.prepare_motion('maintain_pose',dict(reference='current_state',steps=12),self.state)
  self.assertEqual(cmd,dict(xyz=[0,0,.2],quat=[1,0,0,0],hold_steps=12));self.assertEqual(n,12)
  for v in (0,55,True,1.2):
   with self.assertRaises(ValueError):self.s.prepare_motion('maintain_pose',dict(reference='current_state',steps=v),self.state)
 def test_legacy_move_and_tool_contract(self):
  target,cmd,n=self.s.prepare_motion('move',self.args,self.state)
  self.assertEqual(cmd,dict(xyz=target['xyz'],quat=target['quat']));self.assertEqual(n,54)
  self.assertEqual(sum(t['function']['name']=='maintain_pose' for t in tools()),1)
if __name__=='__main__':unittest.main()
