#!/usr/bin/env python3
"""Cartesian state migration integration in DDS226. No CAN/hardware services."""
import os
os.environ['ROS_DOMAIN_ID']='226';os.environ['ROS_LOCALHOST_ONLY']='1'
import argparse,csv,json,subprocess,time
from pathlib import Path
import numpy as np,yaml,rclpy
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray
ROOT=Path(__file__).resolve().parents[1];ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);ap.add_argument('--shared-clock',action='store_true');a=ap.parse_args();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
rclpy.init();node=rclpy.create_node('cartesian_shared_state_mock');jp=node.create_publisher(JointState,'/joint_states',10);gp=node.create_publisher(Float64MultiArray,'/right_cartesian_passive_guard',10);positions=[];effort=[];sp=node.create_subscription(Float64MultiArray,'/right_forward_position_controller/commands',lambda m:positions.append(list(m.data)),10);ep=node.create_subscription(Float64MultiArray,'/right_j4_start_effort_controller/commands',lambda m:effort.append(list(m.data)),10)
q0=np.array([.01,.02,.03,.5,.02,.03,.01]);qa=q0.copy();qa[3]-=.01;ref=out/'reference.csv'
with ref.open('w') as f:
 w=csv.writer(f,lineterminator='\n');w.writerow(['time_s']+[f'q{i}' for i in range(1,8)])
 samples=[(0,0),(.2,0),(.8,.005),(1.4,.005),(2,0),(2.4,0)]
 if a.shared_clock:
  samples=[]
  for t in np.linspace(0,2.4,121):
   delta=0. if t<.2 else .02 if t<1.4 and t>=.8 else 0. if t>=2 else None
   if delta is None:
    x=(t-.2)/.6 if t<.8 else (t-1.4)/.6;h=x**3*(10+x*(-15+6*x));delta=.02*h if t<.8 else .02*(1-h)
   samples.append((t,delta))
 for t,delta in samples:
  q=q0.copy();q[3]+=delta;w.writerow([t,*q])
results={}
try:
 for case in ['from_J4','resume_cartesian','guard_fault','bad_initial_wire']:
  positions.clear();effort.clear();seed=np.zeros(7);seed[3]=-.0112;filt=np.zeros(7)
  if case=='resume_cartesian':seed[:]=np.array([.001,-.002,.001,-.0112,0,.001,.002]);filt[:]=.003
  wire=q0+seed-.06*filt
  if case=='bad_initial_wire':wire=q0.copy()
  log=out/f'{case}.csv';params={'cartesian_position_outer_loop':{'ros__parameters':{'mode':'closed','side':'right','execute':True,'seed_first_command':True,'j4_hold_outer_enabled':False,'j4_hold_initial_correction_rad':0.,'j4_start_ff_enabled':False,'correction_rate_rad_s':.01,'max_correction_rad':.08,'deadband_mm':1.,'velocity_damping_s':.06,'velocity_filter_alpha':.3,'correction_limiter':'uniform_headroom','urdf':str(ROOT/'generated/v10_bimanual_stock_gravity.urdf'),'reference_csv':str(ref),'log':str(log),'hold_seconds':0.,'initial_correction_rad':seed.tolist(),'initial_filtered_velocity_rad_s':filt.tolist(),'expected_initial_actual':qa.tolist(),'expected_retained_reference':wire.tolist()}}};params['cartesian_position_outer_loop']['ros__parameters'].update(shared_clock_enabled=a.shared_clock);
  if a.shared_clock:params['cartesian_position_outer_loop']['ros__parameters']['shared_clock_segments']=[.2,.8,1.,1.4,2.,1.]
  config=out/f'{case}.yaml';config.write_text(yaml.safe_dump(params));console=(out/f'{case}.txt').open('w');p=subprocess.Popen(['/tmp/openarm_cartesian_shared_build/cartesian_outer_loop','--ros-args','--params-file',str(config)],stdout=console,stderr=subprocess.STDOUT,cwd=ROOT,env=os.environ.copy());start=time.monotonic();ready=None
  while p.poll() is None and time.monotonic()-start<8:
   now=time.monotonic()
   if gp.get_subscription_count()>0 and ready is None:ready=now
   if a.shared_clock and positions:wire=np.array(positions[-1])
   gp.publish(Float64MultiArray(data=[0. if case=='guard_fault' and now-start>1.8 else 1.,now,*wire]));rclpy.spin_once(node,timeout_sec=.005)
   if ready is not None and now-ready>.15:
    msg=JointState();msg.header.stamp=node.get_clock().now().to_msg();msg.name=[f'openarm_right_joint{i}' for i in range(1,8)];msg.position=qa.tolist();msg.velocity=[0.]*7;jp.publish(msg)
  if p.poll() is None:p.kill();p.wait();raise RuntimeError('Mock timeout')
  for _ in range(10):rclpy.spin_once(node,timeout_sec=.005)
  console.close();rows=list(csv.DictReader(log.open()));assert not effort
  if case=='bad_initial_wire':assert p.returncode==1 and not positions and not rows
  else:
   assert rows and positions
   first=rows[0];raw=np.array([float(first[f'q_cmd{j}']) for j in range(1,8)]);assert np.max(abs(raw-(q0+seed-.06*filt)))<1e-12
   assert all(abs(float(first[f'correction{j}'])-seed[j-1])<1e-12 and abs(float(first[f'dq_filtered{j}'])-filt[j-1])<1e-12 for j in range(1,8))
   t=np.array([float(r['elapsed_s']) for r in rows]);c=np.array([[float(r[f'correction{j}']) for j in range(1,8)] for r in rows]);assert np.max(abs(c))<=.08;assert np.all(abs(np.diff(c,axis=0))<=.01*np.diff(t)[:,None]+1e-10);assert np.max(abs(c[-1]-c[0]))>1e-5
   assert all(float(r['j4_hold_correction_rad'])==0 and float(r['j4_hold_active'])==0 for r in rows),'J4 second integrator active'
   if a.shared_clock:
    virtual=np.array([float(r['reference_time_s']) for r in rows]);rates=np.array([float(r['trajectory_rate']) for r in rows]);assert np.all(np.diff(virtual)>0) and np.all((rates>=.35-1e-10)&(rates<=1.))
    if case!='guard_fault':assert rates.min()<.99 and virtual[-1]>=2.4-.03
   assert p.returncode==(1 if case=='guard_fault' else 0)
  results[case]={'passed':True,'exit_code':p.returncode,'position_messages':len(positions),'effort_messages':len(effort),'DDS_domain':226,'CAN_opened':False}
finally:node.destroy_node();rclpy.shutdown()
(out/'results.json').write_text(json.dumps(results,indent=2)+'\n');print(json.dumps(results,indent=2))
