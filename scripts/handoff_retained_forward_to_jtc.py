#!/usr/bin/env python3
"""Explicit retained-command handoff only. Default file/config preflight; --execute switches.
Does not change parameters, activate hardware, issue a trajectory, or move the gripper.
"""
import argparse,json,sys,time
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT/'src'),str(ROOT/'scripts')]
from execution.retained_handoff import require_continuity, vector


def verify_retained_command(before, after, source, result):
 try:
  require_continuity(before, after)
 except ValueError:
  comparison = {'source': source, 'observed_rad': list(map(float, after))}
  try:
   comparison['delta_rad'] = (vector(after) - vector(before)).tolist()
  except ValueError:
   pass
  result['failed_continuity_check'] = comparison
  raise

EXPECTED_CONTROLLERS = {
 'right_forward_position_controller': 'active',
 'right_joint_trajectory_controller': 'inactive',
}


def check_controllers(read_states, result):
 # Discovery can expose a partial controller list during driver startup.
 # Re-read once only when the list is incomplete. Explicit conflicts fail.
 samples = result['controller_state_reads'] = []
 for _ in range(2):
  states = read_states()
  samples.append(states)
  if any(name in states and states[name] != expected
         for name, expected in EXPECTED_CONTROLLERS.items()):
   break
  if EXPECTED_CONTROLLERS.keys() <= states.keys():
   return
 raise RuntimeError('unexpected_controllers')

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);p.add_argument('--execute',action='store_true');a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
 import rclpy
 from rclpy.node import Node
 from rcl_interfaces.srv import GetParameters
 from controller_manager_msgs.srv import SwitchController,ListControllers
 from control_msgs.msg import JointTrajectoryControllerState
 from run_right_pose6d_steps import capture
 from j4_terminal_test import latest
 # Use independent passive capture for wire commands, not an old state JSON.
 from left_can_receiver_process import Receiver
 from cartesian_outer_passive_guard import check_snapshot
 rclpy.init();n=Node('retained_forward_to_jtc');refs=[]
 def reference(m):
  r=getattr(m,'reference',getattr(m,'desired',None))
  if list(m.joint_names)==[f'openarm_right_joint{i}' for i in range(1,8)] and r and len(r.positions)==7:refs.append((time.monotonic(),list(r.positions)))
 n.create_subscription(JointTrajectoryControllerState,'/right_joint_trajectory_controller/controller_state',reference,10)
 def call(client,req):
  assert client.wait_for_service(timeout_sec=3);f=client.call_async(req);rclpy.spin_until_future_complete(n,f,timeout_sec=5)
  if not f.done() or f.result() is None:raise RuntimeError('service_timeout_no_retry')
  return f.result()
 rx=None;result={'switch_requested':False,'success':False,'gripper_commands':0}
 try:
  c=n.create_client(ListControllers,'/controller_manager/list_controllers')
  check_controllers(lambda: {x.name:x.state for x in call(c,ListControllers.Request()).controller},result)
  c=n.create_client(GetParameters,'/right_joint_trajectory_controller/get_parameters');req=GetParameters.Request();req.names=['set_last_command_interface_value_as_state_on_activation','open_loop_control'];values=call(c,req).values
  if len(values)!=2 or any(v.type!=1 or not v.bool_value for v in values):raise RuntimeError('retained_activation_and_command_interpolation_not_configured')
  rx=Receiver(a.output/'receiver',bus='can0');deadline=time.monotonic()+3;wire=None
  while time.monotonic()<deadline:
   try:
    snap=rx.snapshot();ok,wire=check_snapshot(snap,time.monotonic())
    if ok:break
   except RuntimeError:pass
   time.sleep(.02)
  if wire is None or not ok:raise RuntimeError('wire_feedback_not_ready')
  result['retained_wire_rad']=list(map(float,wire))
  if not a.execute:result.update(success=True,preflight_only=True);return
  with (a.output/'switch_claim.json').open('x') as f:json.dump(result,f)
  req=SwitchController.Request();req.activate_controllers=['right_joint_trajectory_controller'];req.deactivate_controllers=['right_forward_position_controller'];req.strictness=2;req.activate_asap=True;req.timeout.sec=5;result['switch_requested']=True
  c=n.create_client(SwitchController,'/controller_manager/switch_controller')
  if not call(c,req).ok:raise RuntimeError('switch_rejected')
  deadline=time.monotonic()+2;verified=0
  while time.monotonic()<deadline:
   nspin=time.monotonic();rclpy.spin_once(n,timeout_sec=.01);snap=rx.snapshot();ok,after=check_snapshot(snap,time.monotonic())
   if not ok:raise RuntimeError('post_switch_feedback_invalid')
   verify_retained_command(wire,after,'can_wire_command',result)
   if refs and time.monotonic()-refs[-1][0]<.5:
    verify_retained_command(wire,refs[-1][1],'jtc_reference',result)
    verified+=1
  if not verified:raise RuntimeError('new_controller_reference_not_verified')
  result.update(success=True,verified_samples=verified,trajectory_started=False)
 except Exception as e:result['error']=str(e)
 finally:
  if rx:rx.close()
  (a.output/'result.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));n.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
