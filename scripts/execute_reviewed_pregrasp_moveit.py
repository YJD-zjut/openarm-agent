"""Execute only the explicitly reviewed saved pregrasp via MoveIt ExecuteTrajectory.
Retains saved waypoint positions and timestamps. This saved format has no velocity/
acceleration arrays: controller configured position interpolation applies. No replan,
retiming, gripper command, retry or further stage is performed.
"""
import argparse,json,time,hashlib
from pathlib import Path
import rclpy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from execution.retained_handoff import require_continuity
from rclpy.action import ActionClient
from sensor_msgs.msg import JointState
from trajectory_msgs.msg import JointTrajectoryPoint
from moveit_msgs.action import ExecuteTrajectory
from controller_manager_msgs.srv import ListControllers
p=argparse.ArgumentParser()
p.add_argument('plan',type=Path)
p.add_argument('log',type=Path)
p.add_argument('--goal',type=Path,help='Same six-dimensional target used by the complete chain')
p.add_argument('--review',type=Path,help='Review bound to trajectory AND correction corridor')
p.add_argument('--goal-key',default='pregrasp')
p.add_argument('--trajectory-only',action='store_true',help='Internal low-level stage; explicit opt-out from automatic six-dimensional correction')
a=p.parse_args()
if not a.trajectory_only:
    if a.goal is None or a.review is None:
        p.error('Automatic MoveIt -> pose6d requires --goal and --review; no motion sent. Use the complete chain. --trajectory-only is an explicit low-level opt-out.')
    import subprocess
    result=subprocess.run([sys.executable,str(Path(__file__).with_name('execute_moveit_then_pose6d.py')),
        '--plan',str(a.plan),'--goal',str(a.goal),'--review',str(a.review),
        '--goal-key',a.goal_key,'--output',str(a.log),'--execute'])
    sys.exit(result.returncode)
a.log.mkdir(parents=True,exist_ok=True)
r=json.loads(a.plan.read_text());assert r.get('error_code')==1 and r.get('planning_only') is True
names=[f'openarm_right_joint{i}' for i in range(1,8)];assert r['joint_names']==names and len(r['points'])>=2
claim=a.log/'execution_claim.json'
with claim.open('x') as f:json.dump({'plan_sha256':hashlib.sha256(a.plan.read_bytes()).hexdigest(),'scope':'pregrasp only','unix_ns':time.time_ns(),'automatic_retry':False},f)
rclpy.init();n=rclpy.create_node('execute_reviewed_pregrasp_moveit');samples=[];events=[]
def state(m):
 if all(k in m.name for k in names):samples.append({'received_ns':time.time_ns(),'stamp_ns':m.header.stamp.sec*10**9+m.header.stamp.nanosec,'q':[m.position[m.name.index(k)] for k in names]})
n.create_subscription(JointState,'/joint_states',state,10);out={'scope':'pregrasp only','arm_goal_submitted':False,'gripper_commands':0,'automatic_retry':False,'trajectory_derivatives':'original MoveIt positions, timestamps and derivatives when present; no retiming'}
try:
 end=time.monotonic()+3
 while not samples and time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.1)
 if not samples or abs(time.time_ns()-samples[-1]['stamp_ns'])>10**9:raise RuntimeError('Missing/fresh feedback failed')
 client=n.create_client(ListControllers,'/controller_manager/list_controllers');assert client.wait_for_service(timeout_sec=3)
 f=client.call_async(ListControllers.Request());rclpy.spin_until_future_complete(n,f,timeout_sec=4);controllers={c.name:c.state for c in f.result().controller}
 if controllers.get('right_joint_trajectory_controller')!='active' or controllers.get('right_forward_position_controller')!='inactive':raise RuntimeError('Exclusive controller handoff not verified')
 # JTC reference is the retained command; /joint_states is physical feedback.
 # A t=0 point at actual position can discard load compensation even when
 # activation itself retained the previous command. Reject instead of jumping.
 from control_msgs.msg import JointTrajectoryControllerState
 refs=[]
 def reference(m):
  v=getattr(m,'reference',getattr(m,'desired',None))
  if list(m.joint_names)==names and v and len(v.positions)==7:refs.append(list(v.positions))
 n.create_subscription(JointTrajectoryControllerState,'/right_joint_trajectory_controller/controller_state',reference,10)
 deadline=time.monotonic()+2
 while not refs and time.monotonic()<deadline:rclpy.spin_once(n,timeout_sec=.05)
 if not refs:raise RuntimeError('Fresh JTC retained reference missing')
 require_continuity(refs[-1],r['points'][0]['positions'])
 if r.get('requires_modified_path_collision_and_dynamics_review') and r.get('command_path_review',{}).get('passed') is not True:
  raise RuntimeError('Modified retained-command path requires collision and dynamics review')
 action=ActionClient(n,ExecuteTrajectory,'/execute_trajectory');assert action.wait_for_server(timeout_sec=5)
 goal=ExecuteTrajectory.Goal();goal.trajectory.joint_trajectory.joint_names=names;last=-1
 for x in r['points']:
  t=x['time_from_start_s'];assert t>last;last=t
  point=JointTrajectoryPoint();point.positions=list(map(float,x['positions']));point.velocities=list(map(float,x.get('velocities',[])));point.accelerations=list(map(float,x.get('accelerations',[])));point.time_from_start.sec=int(t);point.time_from_start.nanosec=round((t-int(t))*1e9);goal.trajectory.joint_trajectory.points.append(point)
 f=action.send_goal_async(goal);rclpy.spin_until_future_complete(n,f,timeout_sec=5)
 if not f.done() or f.result() is None or not f.result().accepted:raise RuntimeError('MoveIt execution request rejected or unknown; no retry')
 out['arm_goal_submitted']=True;handle=f.result();result=handle.get_result_async();rclpy.spin_until_future_complete(n,result,timeout_sec=30)
 if not result.done():
  cancel=handle.cancel_goal_async();rclpy.spin_until_future_complete(n,cancel,timeout_sec=3);raise RuntimeError('Execution result timeout; cancellation requested; no retry')
 response=result.result();out.update(action_status=response.status,moveit_error_code=response.result.error_code.val,success=response.result.error_code.val==1)
 end=time.monotonic()+2
 while time.monotonic()<end:rclpy.spin_once(n,timeout_sec=.05)
except Exception as e:out.update(success=False,error=str(e))
finally:
 out['joint_samples']=samples;(a.log/'execution.json').write_text(json.dumps(out,indent=2));print({k:v for k,v in out.items() if k!='joint_samples'},flush=True);n.destroy_node();rclpy.shutdown()
