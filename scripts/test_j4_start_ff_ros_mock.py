#!/usr/bin/env python3
"""Isolated DDS domain; no CAN and no real controller services."""
import os
os.environ['ROS_DOMAIN_ID']='222';os.environ['ROS_LOCALHOST_ONLY']='1'
import csv,json,subprocess,time,signal
from pathlib import Path
import rclpy,yaml,numpy as np
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'results/J4_start_ff_20261113/mock_v3';OUT.mkdir(parents=True,exist_ok=True)
rclpy.init();node=rclpy.create_node('isolated_j4_start_ff_mock');jp=node.create_publisher(JointState,'/joint_states',10);gp=node.create_publisher(Float64MultiArray,'/right_cartesian_passive_guard',10)
q0=[.264553292,.292019531,-.226024262,1.149576562,.226024262,.319867247,.270275425];qa=q0.copy();qa[3]-=.02;received=[];positions=[]
sub=node.create_subscription(Float64MultiArray,'/right_j4_start_effort_controller/commands',lambda m:received.append((time.monotonic(),m.data[0])),10);sp=node.create_subscription(Float64MultiArray,'/right_forward_position_controller/commands',lambda m:positions.append(list(m.data)),10)
ref=OUT/'reference.csv'
with ref.open('w') as f:
 w=csv.writer(f,lineterminator='\n');w.writerow(['time_s']+[f'q{i}' for i in range(1,8)])
 for t in [0,1,2,3,4]:
  q=q0.copy();q[3]+=.01*min(t,2);w.writerow([t,*q])
results={}
try:
 for case in ['normal','signal','guard_fault','disabled']:
  received.clear();positions.clear();params={'cartesian_position_outer_loop':{'ros__parameters':{'side':'right','mode':'open','execute':True,'j4_start_ff_enabled':case!='disabled','urdf':str(ROOT/'generated/v10_bimanual_stock_gravity.urdf'),'reference_csv':str(ref),'log':str(OUT/f'{case}.csv'),'hold_seconds':0.,'expected_initial_actual':qa,'expected_retained_reference':q0,'initial_correction_rad':[0.]*7,'initial_filtered_velocity_rad_s':[0.]*7}}};p=OUT/f'{case}.yaml';p.write_text(yaml.safe_dump(params));console=(OUT/f'{case}.txt').open('w');proc=subprocess.Popen(['/tmp/openarm_j4_start_ff_build/cartesian_outer_loop','--ros-args','--params-file',str(p)],env=os.environ.copy(),stdout=console,stderr=subprocess.STDOUT);begin=time.monotonic();stopped=False;guardfail=False;guard_ready=None
  while proc.poll() is None and time.monotonic()-begin<9:
   now=time.monotonic();m=JointState();m.header.stamp=node.get_clock().now().to_msg();m.name=[f'openarm_right_joint{i}' for i in range(1,8)];m.position=qa;m.velocity=[0.]*7
   if gp.get_subscription_count()>0 and guard_ready is None:guard_ready=now
   if guard_ready is not None and now-guard_ready>.15:jp.publish(m)
   if case=='signal' and now-begin>1 and not stopped:proc.send_signal(signal.SIGINT);stopped=True
   if case=='guard_fault' and now-begin>1:guardfail=True
   gp.publish(Float64MultiArray(data=[0. if guardfail else 1.,now,*q0]));rclpy.spin_once(node,timeout_sec=.005)
  if proc.poll() is None:proc.kill();proc.wait();raise RuntimeError('Mock child timed out')
  for _ in range(20):rclpy.spin_once(node,timeout_sec=.005)
  console.close();values=np.array([v for _,v in received]);peak=float(abs(values).max()) if len(values) else 0
  if case=='disabled':assert len(values)==0
  else:
   assert peak>.1 and peak<=.5+1e-12,(case,peak)
   assert len(values)>=10 and np.max(abs(values[-5:]))==0,(case,'nonzero tail')
  if case in ['signal','guard_fault']:assert proc.returncode==1
  else:assert proc.returncode==0
  results[case]={'passed':True,'returncode':proc.returncode,'max_abs_ff':peak,'last_ff':float(values[-1]) if len(values) else None,'position_messages':len(positions),'effort_messages':len(values),'isolated_ROS_DOMAIN_ID':222,'CAN_opened':False}
finally:node.destroy_node();rclpy.shutdown()
(OUT/'results.json').write_text(json.dumps(results,indent=2)+'\n');print(json.dumps(results,indent=2))
