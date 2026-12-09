"""User-authorized command-preserving right-arm controller handoff only.
No target correction, gripper commands, gains, reference reset or auto retry.
"""
import argparse,json,time,numpy as np,rclpy
from pathlib import Path
from control_msgs.msg import JointTrajectoryControllerState
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray
from controller_manager_msgs.srv import SwitchController,ListControllers
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--output',type=Path,default=Path('logs/trajectory_to_pose6d_20261129'));args=parser.parse_args();p=args.output;p.mkdir(parents=True,exist_ok=True);rclpy.init();n=rclpy.create_node('retained_target_handoff');refs=[];samples=[];reference_received=[0.];names=[f'openarm_right_joint{i}' for i in range(1,8)]
def cs(m):
 r=getattr(m,'reference',getattr(m,'desired',None))
 if list(m.joint_names)==names and r and len(r.positions)==7:refs.append(list(r.positions));reference_received[0]=time.monotonic()
def js(m):
 if all(k in m.name for k in names):samples.append({'stamp_ns':m.header.stamp.sec*10**9+m.header.stamp.nanosec,'q':[m.position[m.name.index(k)] for k in names]})
n.create_subscription(JointTrajectoryControllerState,'/right_joint_trajectory_controller/controller_state',cs,10);n.create_subscription(JointState,'/joint_states',js,10);pub=n.create_publisher(Float64MultiArray,'/right_forward_position_controller/commands',10);end=time.monotonic()+1
while (not refs or not samples) and time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.02)
if not refs or not samples:raise RuntimeError('Missing live reference or state')
if not 0<=time.time_ns()-samples[-1]['stamp_ns']<500_000_000 or time.monotonic()-reference_received[0]>.5:raise RuntimeError('Stale handoff reference or actual state')
if not np.isfinite(refs[-1]).all() or not np.isfinite(samples[-1]['q']).all():raise RuntimeError('Invalid handoff reference or actual state')
if n.count_publishers('/right_forward_position_controller/commands')!=1:raise RuntimeError('Competing forward command source')
ref=refs[-1];before=samples[-1];msg=Float64MultiArray(data=list(map(float,ref)))
def cycle(duration):
 end=time.monotonic()+duration
 while time.monotonic()<end:pub.publish(msg);rclpy.spin_once(n,timeout_sec=0);time.sleep(.02)
lc=n.create_client(ListControllers,'/controller_manager/list_controllers');assert lc.wait_for_service(timeout_sec=3);future=lc.call_async(ListControllers.Request());rclpy.spin_until_future_complete(n,future,timeout_sec=3);states={c.name:c.state for c in future.result().controller}
if states.get('right_joint_trajectory_controller')!='active' or states.get('right_forward_position_controller')!='inactive':raise RuntimeError('Unexpected initial controller state')
claim=p/'handoff_claim.json'
with claim.open('x') as f:json.dump({'retained_reference':ref,'before':before,'authorization':'User agreed trajectory then six-dimensional correction; this step switches retaining existing reference only','unix_ns':time.time_ns()},f)
cycle(.3);client=n.create_client(SwitchController,'/controller_manager/switch_controller');assert client.wait_for_service(timeout_sec=3);req=SwitchController.Request();req.activate_controllers=['right_forward_position_controller'];req.deactivate_controllers=['right_joint_trajectory_controller'];req.strictness=2;req.activate_asap=True;req.timeout.sec=5;f=client.call_async(req);deadline=time.monotonic()+6
while not f.done() and time.monotonic()<deadline:cycle(.02)
ok=f.done() and f.result() is not None and f.result().ok
if ok:
 # Switch response establishes ownership; wait for a real post-switch state,
 # not another unconditional two-second hold. Later passive capture retains
 # the original stable actual/wire binding before any correction starts.
 switched_ns=time.time_ns();deadline=time.monotonic()+2.
 while (not samples or samples[-1]['stamp_ns']<=switched_ns) and time.monotonic()<deadline:cycle(.02)
 if not samples or samples[-1]['stamp_ns']<=switched_ns:raise RuntimeError('Post-switch feedback missing')
future=lc.call_async(ListControllers.Request());rclpy.spin_until_future_complete(n,future,timeout_sec=3);afterstates={c.name:c.state for c in future.result().controller} if future.done() and future.result() else None
out={'switch_ok':bool(ok),'retained_reference_rad':ref,'before':before,'after':samples[-1] if samples else None,'controllers_after':afterstates,'published_target_constant':True,'cartesian_correction_started':False,'gripper_commands':0,'automatic_retry':False};(p/'handoff_result.json').write_text(json.dumps(out,indent=2));print(out);n.destroy_node();rclpy.shutdown()
