"""Isolated DDS domain mock: NO CAN sockets, NO hardware node, NO motor I/O."""
import csv,json,os,subprocess,sys,time
from pathlib import Path
# Set isolation before rclpy initializes; never use the hardware DDS domain.
os.environ['ROS_DOMAIN_ID']='219'
os.environ['ROS_LOCALHOST_ONLY']='1'
import numpy as np
import rclpy
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray
ROOT=Path(__file__).resolve().parents[2]
OUT=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'results/cartesian_outer_loop/mock'
OUT.mkdir(exist_ok=False)
qref=np.array([.256923781,.293545434,-.221828031,1.1270695,.224116884,.312237736,.258831159])
bias=np.array([0,.015,-.012,0,0,0,0]);qinitial=qref-bias
reference=OUT/'reference.csv';reference.write_text('time_s,q1,q2,q3,q4,q5,q6,q7\n'+','.join(map(str,[0,*qref]))+'\n'+','.join(map(str,[3,*qref]))+'\n')
rclpy.init();node=rclpy.create_node('isolated_cartesian_test_plant')
state=node.create_publisher(JointState,'/joint_states',10)
guard=node.create_publisher(Float64MultiArray,'/right_cartesian_passive_guard',1)
cmd=qref.copy();count=0

def callback(msg):
 global cmd,count
 cmd=np.array(msg.data);count+=1
subscription=node.create_subscription(Float64MultiArray,'/right_forward_position_controller/commands',callback,1)
results={}
for mode,execute in [('dry',False),('open',True),('closed',True),('warm',True)]:
 actual=qinitial.copy();seed=np.zeros(7);seed[1]=.004 if mode=='warm' else 0.;cmd=qref+seed;count=0
 log=OUT/f'{mode}.csv';modearg='closed' if mode in ('dry','closed','warm') else 'open'
 args=['/tmp/openarm_cartesian_outer_build/cartesian_outer_loop','--ros-args']
 params={'mode':modearg,'execute':str(execute).lower(),'reference_csv':str(reference),'urdf':str(ROOT/'generated/v10_bimanual_stock_gravity.urdf'),'log':str(log),'hold_seconds':'0.3','expected_initial_actual':json.dumps(qinitial.tolist()),'expected_retained_reference':json.dumps((qref+seed).tolist()),'initial_correction_rad':json.dumps(seed.tolist()),'initial_filtered_velocity_rad_s':json.dumps([0.]*7)}
 for k,v in params.items():args+=['-p',f'{k}:={v}']
 with (OUT/f'{mode}.stdout').open('w') as stdout:
  proc=subprocess.Popen(args,stdout=stdout,stderr=subprocess.STDOUT)
  deadline=time.monotonic()+8;last=time.monotonic()
  while proc.poll() is None and time.monotonic()<deadline:
   now=time.monotonic();dt=min(now-last,.02);last=now
   if execute:actual+=(cmd-bias-actual)*min(1,dt/.12)
   m=JointState();m.header.stamp=node.get_clock().now().to_msg();m.name=[f'openarm_right_joint{i}' for i in range(1,8)];m.position=actual.tolist();m.velocity=[0.]*7;state.publish(m)
   guard.publish(Float64MultiArray(data=[1.,now,*cmd.tolist()]))
   rclpy.spin_once(node,timeout_sec=.002)
  if proc.poll() is None:proc.kill();raise AssertionError('mock timeout')
  assert proc.returncode==0,(mode,(OUT/f'{mode}.stdout').read_text())
 rows=list(csv.DictReader(log.open()));assert len(rows)>100
 if mode=='dry':assert count==0,'Dry run created position commands'
 if mode=='open':assert all(abs(float(r[f'q_cmd{i+1}'])-qref[i])<1e-12 for r in rows for i in range(7))
 error=[np.linalg.norm([float(r[k]) for k in ('ex','ey','ez')]) for r in rows]
 results[mode]={'samples':len(rows),'published_commands':count,'initial_error_m':error[0],'final_error_m':error[-1]}
assert results['closed']['final_error_m']<results['open']['final_error_m']*.6
# Stale passive monitor must prevent all position publication and return failure.
count=0
fault_log=OUT/'stale_guard.csv'
args=['/tmp/openarm_cartesian_outer_build/cartesian_outer_loop','--ros-args']
params['log']=str(fault_log);params['mode']='closed';params['execute']='true'
for k,v in params.items():args+=['-p',f'{k}:={v}']
with (OUT/'stale_guard.stdout').open('w') as stdout:
 proc=subprocess.Popen(args,stdout=stdout,stderr=subprocess.STDOUT)
 deadline=time.monotonic()+5
 while proc.poll() is None and time.monotonic()<deadline:
  now=time.monotonic();m=JointState();m.header.stamp=node.get_clock().now().to_msg();m.name=[f'openarm_right_joint{i}' for i in range(1,8)];m.position=qinitial.tolist();m.velocity=[0.]*7;state.publish(m)
  guard.publish(Float64MultiArray(data=[1.,now-1.,*qref.tolist()]))
  rclpy.spin_once(node,timeout_sec=.002)
 if proc.poll() is None:proc.kill();raise AssertionError('fault mock timeout')
 assert proc.returncode==1 and count==0,'Stale guard failed to inhibit commands'
results['stale_guard']={'returncode':proc.returncode,'published_commands':count}

(OUT/'result.json').write_text(json.dumps({'passed':True,'hardware_IO':False,'DDS_domain':os.environ['ROS_DOMAIN_ID'],'results':results},indent=2))
node.destroy_node();rclpy.shutdown();print(json.dumps(results,indent=2))
