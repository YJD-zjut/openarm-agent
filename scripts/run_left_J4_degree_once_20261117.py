"""One reviewed left whole-arm Y cycle; stop retains driver last target."""
import argparse,hashlib,json,math,time,sys
from pathlib import Path
import numpy as np
from left_can_receiver_process import Receiver,PHASES
from analyze_mit_tracking_offline import decode_command,decode_feedback
from mit_reviewed_speed_policy import ReviewedSpeedMonitor
from position_code_math import stable_position_command, intended_position_code
from mit_operating_monitor import OperatingPolicy
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
KP=[540,540,495,475,108,163,108];KD=[2293,2129,1638,1474,655,573,491]

def validate_publish_time(now,scheduled,previous):
 if now-scheduled>=.06 or now-previous>=.06:raise RuntimeError("Publisher scheduling gap")

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--approved-sha256',required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--execute',action='store_true');a=ap.parse_args();assert a.execute
 raw=a.plan.read_bytes();assert hashlib.sha256(raw).hexdigest()==a.approved_sha256;p=json.loads(raw);assert p['duration_sec']==27 and p['motion_sec']==3 and p['hold_sec']==24 and p['kind']=='left_J4_degree_once' and p['maximum_executions']==1 and p['offline_only'] and not p['execution_allowed'];assert not a.output.exists();assert p['runtime_policy']==OperatingPolicy(reported_speed_stop_rad_s=.35).to_dict()
 assert all(sample['phase'] in PHASES for sample in p['samples']),'Unsupported receiver phase in plan; rejected before hardware I/O'
 for source,digest in p['source_sha256'].items():assert hashlib.sha256((ROOT/source).read_bytes()).hexdigest()==digest,source
 m=json.loads((ROOT/'generated/stage3_left_comparison_20261111/staging/manifest.json').read_text())
 for f,h in [(m['library'],m['library_sha256']),(m['config'],m['config_sha256'])]:assert hashlib.sha256(Path(f).read_bytes()).hexdigest()==h
 loaded=[]
 for f in Path('/proc').glob('[0-9]*/maps'):
  try:
   if m['library'] in f.read_text():loaded.append(int(f.parent.name))
  except OSError:pass
 assert len(loaded)==1,loaded
 import rclpy
 from std_msgs.msg import Float64MultiArray
 from controller_manager_msgs.srv import ListControllers,ListHardwareComponents
 from rcl_interfaces.srv import GetParameters
 rclpy.init();node=rclpy.create_node('left_Y_gravity_once');pub=node.create_publisher(Float64MultiArray,'/left_forward_position_controller/commands',1)
 def call(typ,name):
  c=node.create_client(typ,'/controller_manager/'+name);assert c.wait_for_service(timeout_sec=5);f=c.call_async(typ.Request());rclpy.spin_until_future_complete(node,f,timeout_sec=5);assert f.done() and f.result();return f.result()
 assert {x.name:x.state.label for x in call(ListHardwareComponents,'list_hardware_components').component}=={'openarm_left_hardware_interface':'active'}
 controllers={x.name:x.state for x in call(ListControllers,'list_controllers').controller};assert controllers.get('left_forward_position_controller')=='active' and controllers.get('left_gravity_effort_controller')=='active'
 client=node.create_client(GetParameters,'/left_gravity_match_node/get_parameters');assert client.wait_for_service(timeout_sec=3);request=GetParameters.Request();request.names=['enabled','freeze'];future=client.call_async(request);rclpy.spin_until_future_complete(node,future,timeout_sec=3);assert future.done() and future.result().values[0].bool_value and not future.result().values[1].bool_value
 deadline=time.monotonic()+3
 while pub.get_subscription_count()!=1 and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.02)
 assert pub.get_subscription_count()==1;assert node.count_publishers('/left_forward_position_controller/commands')==1
 a.output.mkdir();assert hashlib.sha256(Path(__file__).read_bytes()).hexdigest()==p['executor_sha256'];checklog=(a.output/'checks.jsonl').open('x',buffering=1)
 receiver=Receiver(a.output/'receiver');phase=['preflight'];sent=None
 kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','left');path=np.array([r['q'] for r in p['samples']]);initial=np.array(p['start_actual']);lower=kin.lower_bounds.copy();latched=[True]
 report={'completed':False,'fault':None,'trajectory_commands':0,'automatic_disable':False,'pid':loaded[0],'plan_sha256':a.approved_sha256,'receiver_process_isolated':True}
 def change_phase(label):receiver.set_phase(label);phase[0]=label
 def snapshot():
  state=receiver.snapshot()
  if state['fault'] is not None:raise RuntimeError('Independent monitor: '+json.dumps(state['fault']))
  return {(key.rsplit('_',1)[0],int(key.rsplit('_',1)[1])):value for key,value in state['latest'].items()}
 def check(expected=None):
  assert Path('/proc/'+str(p['gravity_bridge_PID'])+'/cmdline').read_bytes().split(b'\0')[0].endswith(b'gravity_match_node'),'Gravity process missing or changed'
  snap=snapshot();now=time.monotonic()
  qs=[];refs=[]
  for j in range(1,8):
   assert ('actual',j) in snap and ('command',j) in snap,'Incomplete feedback/command'
   tf,b=snap['actual',j];tc,c=snap['command',j];assert now-tf<.1 and now-tc<.1,'Stale feedback/command';assert b['state']==1
   assert [c['kp_code'],c['kd_code'],c['v_code']]==[KP[j-1],KD[j-1],2047],'Gain/vref changed'
   cap=[6,6,3.5,3.5,2,1.5,1.5][j-1];lsb=2*(54 if j<=2 else 28 if j<=4 else 10)/4095;assert abs(c['ff'])<=cap+lsb,'FF outside existing right-arm caps'
   qs.append(b['q']);refs.append(c['q'])
  q=np.array(qs);ref=np.array(refs)
  if q[3]>=0:latched[0]=True
  low=lower.copy()
  if latched[0]:low[3]=0
  assert np.all(q>=low-1e-10) and np.all(q<=kin.upper_bounds+1e-10),'Actual hard joint limit'
  assert np.all(q>=path.min(axis=0)-.06) and np.all(q<=path.max(axis=0)+.06),'Actual corridor'
  assert max(abs(q-ref))<.06,'Reference error'
  if expected is not None:assert max(abs(ref-expected))<.002,'Unexpected command reference'
  checklog.write(json.dumps({'t':now,'phase':phase[0],'q':qs,'ref':refs,'hard_limits_normal':True})+'\n');return q,ref
 def stationary(holding_phase):
  state=receiver.snapshot();assert state['fault'] is None;assert state['window_phase']==holding_phase
  assert len(state['windows'])==7
  for joint,b in state['windows'].items():
   assert b['n']>800 and b['duration']>9.8,'Insufficient hold evidence'
   assert b['span']<.003,'Hold drift: '+holding_phase+' J'+joint
 try:
  deadline=time.monotonic()+10
  while True:
   try:
    ready=receiver.snapshot()
    if len(ready['latest'])==14:break
   except RuntimeError:
    if receiver.process.poll() is not None or time.monotonic()>deadline:raise
   if time.monotonic()>deadline:raise RuntimeError('Receiver startup timeout')
   time.sleep(.02)
  time.sleep(.15);startpre=time.monotonic()
  while time.monotonic()-startpre<3:check(np.array(p['start_reference']));time.sleep(.02)
  q,ref=check(np.array(p['start_reference']));assert [intended_position_code(q) for q in ref]==[intended_position_code(q) for q in p['start_reference']];assert max(abs(q-initial))<.003,'Actual start drifted'
  state=receiver.snapshot();assert state['window_phase']=='preflight' and len(state['windows'])==7
  for b in state['windows'].values():assert b['n']>100 and b['span']<.003,'Not stationary before Y'
  for j in range(1,8):
   ff=state['latest'][f'command_{j}'][1]['ff'];assert abs(ff-p['start_expected_FF_sdk'][j-1])<=p['initial_FF_tolerance_sdk'][j-1],'Initial FF/model mismatch'
  with (a.plan.parent/'execution_claim.json').open('x') as claim:json.dump({'plan_sha256':a.approved_sha256,'claimed_at_wall_ns':time.time_ns()},claim)
  change_phase('initial_hold');start=time.monotonic();previous=start
  for sample in p['samples']:
   deadline=start+sample['t'];delay=deadline-time.monotonic()
   if delay>0:time.sleep(delay)
   now=time.monotonic();validate_publish_time(now,deadline,previous);previous=now
   if sample['phase']!=phase[0] and phase[0].endswith('hold'):stationary(phase[0])
   change_phase(sample['phase'])
   check(np.array(p['start_reference']) if sent is None else sent)
   msg=Float64MultiArray();msg.data=[stable_position_command(q) for q in sample['q']];pub.publish(msg);sent=np.array(sample['q']);report['trajectory_commands']+=1
  stationary('final_hold');report['completed']=True;report['motion_end_t']=time.monotonic();change_phase('independent_hold');holdstart=time.monotonic()
  while time.monotonic()-holdstart<3:check(sent);time.sleep(.02)
  state=receiver.snapshot();assert state['window_phase']=='independent_hold';stats={}
  for joint,b in state['windows'].items():stats[joint]={'span':b['span'],'end':b['end'],'stationary':b['span']<.003 and b['duration']>2.8}
  assert len(stats)==7
  report['independent_hold']=stats;report['hold_passed']=all(x['stationary'] for x in stats.values());report['final_actual'],report['final_reference']=[x.tolist() for x in check(sent)]
 except Exception as e:
  report['fault']=repr(e);change_phase('abort_hold');end=time.monotonic()+12
  while time.monotonic()<end:time.sleep(.05)
  try:snap=snapshot()
  except Exception:snap={}
  report['last_feedback']={str(j):snap.get(('actual',j)) for j in range(1,8)};report['last_commands']={str(j):snap.get(('command',j)) for j in range(1,8)}
 finally:
  receiver.close();checklog.close()
  childout=a.output/'receiver/receiver_outcome.json'
  if childout.exists():report['receiver_outcome']=json.loads(childout.read_text())
  source=a.output/'receiver/raw_can.jsonl'
  if source.exists():(a.output/'raw_can.jsonl').hardlink_to(source)
  (a.output/'outcome.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));node.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
