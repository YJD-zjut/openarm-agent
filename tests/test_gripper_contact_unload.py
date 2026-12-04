"""No ROS nodes/hardware: regression of blocked-goal retention and repeated squeeze."""
import sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parents[1]/'scripts'))
from slow_gripper_action import SlowGripperAction,GripperStepResult
class Logger:
 def info(self,*a):pass
 def warn(self,*a):pass
 def error(self,*a):pass
class Client:
 def wait_for_server(self,**kwargs):return True
class Harness:
 run=SlowGripperAction.run
 hold_measured_after_stop=SlowGripperAction.hold_measured_after_stop
 def __init__(self,start,target,first):
  self.current=start;self.target_position=target;self.max_effort=3.;self.duration=0.;self.steps=20;self.settle_time=0.;self.stop_on_stall=True;self.position_epsilon=.0005;self.stagnant_steps=3;self.client=Client();self.calls=[];self.first=first;self.last_outcome=None;self.stale=False;self.all_stationary=False
 def get_logger(self):return Logger()
 def wait_for_current_position(self,**kwargs):
  if self.stale:raise RuntimeError('stale state')
  return self.current
 def send_goal(self,value):
  self.calls.append(value)
  if len(self.calls)==1:
   if self.first.position is not None:self.current=self.first.position
   return self.first
  if self.all_stationary:return GripperStepResult(True,self.current,3.,False,True)
  return GripperStepResult(True,self.current,3.,False,True)
class ContactUnload(unittest.TestCase):
 def test_stalled_close_replaces_residual_goal(self):
  h=Harness(.044,0.,GripperStepResult(True,.02,3.,True,False));self.assertTrue(h.run());self.assertEqual(len(h.calls),2);self.assertEqual(h.calls[-1],.02);self.assertEqual(h.last_outcome['state'],'contact_candidate');self.assertFalse(h.last_outcome['grasp_confirmed'])
 def test_stalled_open_never_continues_twenty_steps(self):
  h=Harness(.025,.044,GripperStepResult(True,.025,3.,True,False));self.assertFalse(h.run());self.assertEqual(len(h.calls),2);self.assertEqual(h.calls[-1],.025)
 def test_position_tolerance_success_still_unloads_at_end(self):
  h=Harness(.044,.02,GripperStepResult(True,.025,3.,False,True));h.stagnant_steps=100;self.assertTrue(h.run());self.assertEqual(len(h.calls),21);self.assertEqual(h.calls[-1],.025)
 def test_stagnation_stops_and_unloads(self):
  h=Harness(.044,0.,GripperStepResult(True,.03,3.,False,True));self.assertTrue(h.run());self.assertLess(len(h.calls),20);self.assertEqual(h.calls[-1],.03)
 def test_failed_action_stops_with_measured_target(self):
  h=Harness(.044,0.,GripperStepResult(False,.03));self.assertFalse(h.run());self.assertEqual(h.calls[-1],.03);self.assertEqual(len(h.calls),2)
 def test_stale_feedback_never_invents_hold(self):
  h=Harness(.044,0.,GripperStepResult(True,.02));h.stale=True;self.assertFalse(h.hold_measured_after_stop('test'));self.assertEqual(h.calls,[])
 def test_invalid_target_rejected_before_send(self):
  h=Harness(.044,-.1,GripperStepResult(True));self.assertRaises(ValueError,h.run);self.assertEqual(h.calls,[])
if __name__=='__main__':unittest.main()
