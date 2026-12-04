#!/usr/bin/env python3
"""Return-withdrawal ROS integration in domain225, localhost only. No CAN/hardware services."""
import os
os.environ['ROS_DOMAIN_ID']='225';os.environ['ROS_LOCALHOST_ONLY']='1'
import csv,json,subprocess,time,signal,argparse
from pathlib import Path
import numpy as np,yaml,rclpy
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64MultiArray
ROOT=Path(__file__).resolve().parents[1]
ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);args=ap.parse_args();out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
rclpy.init();node=rclpy.create_node('j4_hold_outer_offline_mock');jp=node.create_publisher(JointState,'/joint_states',10);gp=node.create_publisher(Float64MultiArray,'/right_cartesian_passive_guard',10);positions=[];effort=[]
sp=node.create_subscription(Float64MultiArray,'/right_forward_position_controller/commands',lambda m:positions.append(list(m.data)),10);ep=node.create_subscription(Float64MultiArray,'/right_j4_start_effort_controller/commands',lambda m:effort.append(list(m.data)),10)
q0=[.01,.02,.03,.5,.02,.03,.01];qa=q0.copy();qa[3]-=.01;ref=out/'reference.csv'
with ref.open('w') as f:
 w=csv.writer(f,lineterminator='\n');w.writerow(['time_s']+[f'q{i}' for i in range(1,8)])
 for t,delta in [(0,0),(.2,0),(1.2,.005),(1.7,.005),(2.9,0),(3.4,0)]:
  q=q0.copy();q[3]+=delta;w.writerow([t,*q])
results={}
try:
 for case in ['normal','warm_seed','off','guard_fault','bad_initial_wire']:
  positions.clear();effort.clear();seed=.01 if case in ['warm_seed','bad_initial_wire'] else -.002 if case in ['normal','guard_fault'] else 0.;wire=q0.copy();wire[3]+=seed if case!='bad_initial_wire' else 0.
  log=out/f'{case}.csv';params={'cartesian_position_outer_loop':{'ros__parameters':{'side':'right','mode':'open','execute':True,'j4_start_ff_enabled':False,'j4_hold_outer_enabled':case!='off','j4_hold_initial_correction_rad':seed,'j4_return_withdraw_enabled':case!='off','j4_initial_withdraw_start_s':.2 if case!='off' else -1.,'j4_hold_windows_s':[1.2,1.7,2.9,3.4],'correction_rate_rad_s':.01,'max_correction_rad':.08,'deadband_mm':1.,'urdf':str(ROOT/'generated/v10_bimanual_stock_gravity.urdf'),'reference_csv':str(ref),'log':str(log),'hold_seconds':0.,'expected_initial_actual':qa,'expected_retained_reference':wire}}};config=out/f'{case}.yaml';config.write_text(yaml.safe_dump(params));console=(out/f'{case}.txt').open('w');proc=subprocess.Popen(['/tmp/openarm_j4_both_build/cartesian_outer_loop','--ros-args','--params-file',str(config)],cwd=ROOT,stdout=console,stderr=subprocess.STDOUT,env=os.environ.copy());start=time.monotonic();ready=None
  while proc.poll() is None and time.monotonic()-start<7:
   now=time.monotonic()
   if gp.get_subscription_count()>0 and ready is None:ready=now
   gp.publish(Float64MultiArray(data=[0. if case=='guard_fault' and now-start>2.5 else 1.,now,*wire]));rclpy.spin_once(node,timeout_sec=.005)
   if ready is not None and now-ready>.15:
    m=JointState();m.header.stamp=node.get_clock().now().to_msg();m.name=[f'openarm_right_joint{i}' for i in range(1,8)];m.position=qa;m.velocity=[0.]*7;jp.publish(m)
  if proc.poll() is None:proc.kill();proc.wait();raise RuntimeError('Mock timed out')
  for _ in range(10):rclpy.spin_once(node,timeout_sec=.005)
  console.close();rows=list(csv.DictReader(log.open()));assert not effort,'Unexpected effort output'
  if case=='bad_initial_wire':assert proc.returncode==1 and not positions and not rows
  else:
   assert rows and positions
   t=np.array([float(r['elapsed_s']) for r in rows]);corr=np.array([float(r['j4_hold_correction_rad']) for r in rows]);active=np.array([int(r['j4_hold_active']) for r in rows]);diff=np.diff(corr);dt=np.diff(t);assert np.all(abs(diff)<=.01*dt+1e-10);assert np.max(abs(corr))<=.08
   withdraw=np.array([int(r['j4_withdraw_active']) for r in rows]);assert np.all(abs(diff[(active[1:]==0)&(withdraw[1:]==0)])<1e-12),'Correction changed outside hold/withdrawal'
   assert all(abs(float(r['q_cmd4'])-float(r['q_ref4'])-float(r['j4_hold_correction_rad']))<1e-12 for r in rows)
   if case=='normal':
    mid=(t>=2.8)&(t<2.9);assert np.any(mid) and np.max(abs(corr[mid]))<1e-12,'Withdrawal did not reach zero'
    assert np.any(withdraw),'No withdrawal applied'
    initial_mid=(t>=.8)&(t<1.2);assert np.any(initial_mid) and np.max(abs(corr[initial_mid]))<1e-12,'Initial negative correction was not withdrawn'
    assert np.any(withdraw[(t>=.2)&(t<1.2)]) and np.any(withdraw[(t>=1.7)&(t<2.9)]),'Both directions not exercised'
    assert abs(float(rows[0]['q_cmd4'])-(q0[3]+seed))<1e-12
   for j in [1,2,3,5,6,7]:assert len(set(r[f'q_published{j}'] for r in rows))==1
   if case=='off':assert np.max(abs(corr))==0 and all(float(r['q_cmd4'])==float(r['q_ref4']) for r in rows)
   else:assert corr[-1]>seed
   assert proc.returncode==(1 if case=='guard_fault' else 0)
   if case=='guard_fault':assert withdraw[-1]==1 and corr[-1]>0,'Fault was not tested during active withdrawal'
   if case=='warm_seed':assert abs(float(rows[0]['q_cmd4'])-(q0[3]+seed))<1e-12
  results[case]={'passed':True,'exit_code':proc.returncode,'position_messages':len(positions),'effort_messages':len(effort),'CAN_opened':False,'DDS_domain':225}
finally:node.destroy_node();rclpy.shutdown()
(out/'results.json').write_text(json.dumps(results,indent=2)+'\n');print(json.dumps(results,indent=2))
