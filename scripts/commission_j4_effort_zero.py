#!/usr/bin/env python3
"""Activate only the existing ROS forward effort interface at zero; no position/CAN commands."""
import json,socket,struct,time,sys
from pathlib import Path
import numpy as np,PyKDL as kdl
import rclpy
from controller_manager_msgs.srv import SwitchController,ListControllers
from std_msgs.msg import Float64MultiArray
from watch_encoder_static_candidate import StaticWatch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from calibration.homing_hardware import make_gravity_chain
OUT=ROOT/'logs/J4_start_ff_zero_commission_20261113_01';OUT.mkdir(exist_ok=False)
assert json.load(open(ROOT/'logs/J4_start_ff_pre_hold_20261113_01/outcome.json'))['static_watch_passed']
rclpy.init();node=rclpy.create_node('commission_j4_effort_zero');pub=node.create_publisher(Float64MultiArray,'/right_j4_start_effort_controller/commands',1)
def call(typ,name,req):
 c=node.create_client(typ,'/controller_manager/'+name);assert c.wait_for_service(timeout_sec=3);f=c.call_async(req);rclpy.spin_until_future_complete(node,f,timeout_sec=3);assert f.done() and f.result() is not None;return f.result()
report={'extra_ff_command_nm':0.,'position_commands_sent':0,'hardware_restarted':False,'fault':None,'complete':False}
watch=StaticWatch();chain=make_gravity_chain(ROOT/'generated/v10_bimanual_stock_gravity.urdf');solver=kdl.ChainDynParam(chain,kdl.Vector(0,0,-9.81));latest={};residual=[]
try:
 states={x.name:x.state for x in call(ListControllers,'list_controllers',ListControllers.Request()).controller};assert states['right_j4_start_effort_controller']=='inactive' and states['right_forward_position_controller']=='active'
 for _ in range(20):pub.publish(Float64MultiArray(data=[0.]));rclpy.spin_once(node,timeout_sec=.01)
 req=SwitchController.Request();req.activate_controllers=['right_j4_start_effort_controller'];req.strictness=2;assert call(SwitchController,'switch_controller',req).ok
 states=call(ListControllers,'list_controllers',ListControllers.Request()).controller;ctrl=next(x for x in states if x.name=='right_j4_start_effort_controller');assert ctrl.state=='active' and list(ctrl.claimed_interfaces)==['openarm_right_joint4/effort']
 with (OUT/'raw_can.jsonl').open('x',buffering=1) as raw,socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as bus:
  bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1);bus.bind(('can0',));bus.settimeout(.005);start=time.monotonic();lastpub=0
  while time.monotonic()-start<6:
   now=time.monotonic()
   if now-lastpub>.02:pub.publish(Float64MultiArray(data=[0.]));rclpy.spin_once(node,timeout_sec=0);lastpub=now
   try:frame=bus.recv(72)
   except socket.timeout:continue
   ident,size=struct.unpack_from('=IB',frame);data=frame[8:8+size];raw.write(json.dumps({'t':now,'id':ident,'data':data.hex()})+'\n');watch.feed(ident,data,now)
   if now-start>.2:watch.check_fresh(now)
   if watch.fault:raise RuntimeError(watch.fault)
   if set(watch.feedback)==set(range(1,9)) and 4 in watch.commands:
    qa=kdl.JntArray(7);tau=kdl.JntArray(7)
    for j in range(7):qa[j]=-12.5+watch.feedback[j+1][1]*25/65535
    assert solver.JntToGravity(qa,tau)>=0
    if ident==4:
     from analyze_mit_tracking_offline import decode_command
     ff=decode_command(data,10,28)['ff'];expected=float(np.clip(.75*tau[3],-3.5,3.5));residual.append(ff-expected)
  assert residual and max(abs(x) for x in residual)<2*56/4095
 report.update(complete=True,wire_FF_minus_native_model_max_abs=max(abs(x) for x in residual),fixed_reference=True,claimed_interfaces=list(ctrl.claimed_interfaces))
except Exception as e:report['fault']=str(e);raise
finally:
 for _ in range(10):pub.publish(Float64MultiArray(data=[0.]));rclpy.spin_once(node,timeout_sec=.01)
 (OUT/'outcome.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));node.destroy_node();rclpy.shutdown()
