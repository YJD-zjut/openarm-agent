"""One reviewed left whole-arm Y cycle; stop retains driver last target."""
import argparse,hashlib,json,math,socket,struct,threading,time,sys
from pathlib import Path
import numpy as np
from collections import deque
from analyze_mit_tracking_offline import decode_command,decode_feedback
from mit_reviewed_speed_policy import ReviewedSpeedMonitor
from collect_can_dual_timestamps import ancillary_timestamp
from position_code_math import stable_position_command, intended_position_code
from mit_operating_monitor import OperatingPolicy
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from controllers.serial_chain_kinematics import SerialChainKinematics
KP=[540,540,495,475,108,163,108];KD=[2293,2129,1638,1474,655,573,491]

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--approved-sha256',required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--execute',action='store_true');a=ap.parse_args();assert a.execute
 raw=a.plan.read_bytes();assert hashlib.sha256(raw).hexdigest()==a.approved_sha256;p=json.loads(raw);assert p['duration_sec']==104 and p['motion_sec']==20 and p['hold_sec']==84 and p['kind']=='left_Y_once' and p['maximum_executions']==1 and p['offline_only'] and not p['execution_allowed'];assert not a.output.exists();assert p['runtime_policy']==OperatingPolicy(reported_speed_stop_rad_s=.35).to_dict()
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
 rclpy.init();node=rclpy.create_node('left_Y_once');pub=node.create_publisher(Float64MultiArray,'/left_forward_position_controller/commands',1)
 def call(typ,name):
  c=node.create_client(typ,'/controller_manager/'+name);assert c.wait_for_service(timeout_sec=5);f=c.call_async(typ.Request());rclpy.spin_until_future_complete(node,f,timeout_sec=5);assert f.done() and f.result();return f.result()
 assert {x.name:x.state.label for x in call(ListHardwareComponents,'list_hardware_components').component}=={'openarm_left_hardware_interface':'active'}
 assert {x.name:x.state for x in call(ListControllers,'list_controllers').controller}.get('left_forward_position_controller')=='active'
 deadline=time.monotonic()+3
 while pub.get_subscription_count()!=1 and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.02)
 assert pub.get_subscription_count()==1;assert node.count_publishers('/left_forward_position_controller/commands')==1
 a.output.mkdir();assert hashlib.sha256(Path(__file__).read_bytes()).hexdigest()==p['executor_sha256'];trace=(a.output/'raw_can.jsonl').open('x',buffering=1);ev=(a.output/'monitor_events.jsonl').open('x',buffering=1);checklog=(a.output/'checks.jsonl').open('x',buffering=1)
 holding_history={j:deque() for j in range(1,8)};latest={};rows=[];raw_rows=[];all_events=[];faults=[];lock=threading.Lock();done=threading.Event();phase=['preflight'];monitor=ReviewedSpeedMonitor();index=[0]
 bus=socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW);bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1);bus.setsockopt(socket.SOL_SOCKET,64,1);bus.setsockopt(socket.SOL_SOCKET,40,1);bus.bind(('can1',));bus.settimeout(.05)
 def recv():
  try:
   while not done.is_set():
    try:f,anc,flags,address=bus.recvmsg(72,socket.CMSG_SPACE(16)+socket.CMSG_SPACE(4))
    except socket.timeout:continue
    now=time.monotonic();hostwall=time.time_ns();kernel,drops=ancillary_timestamp(anc,flags);assert drops==0,'CAN RX queue overflow';i=struct.unpack_from('=I',f)[0]&0x1fffffff;d=f[8:8+f[4]];row={'t':now,'phase':phase[0],'id':i,'data':d.hex(),'host_wall_ns':hostwall,'kernel_realtime_ns':kernel,'rxq_drop_count':drops};index[0]+=1;decoded=None;kind=None;j=i-16 if 17<=i<=23 else i
    if len(d)==8 and 1<=j<=7:
     v,t=(45,54) if j<=2 else (10,28) if j<=4 else (30,10)
     if 17<=i<=23 and d[0]&15==j and not (d[1]==0 and d[2] in (0x33,0x55)):
      decoded=decode_feedback(d,v,t,j);kind='actual';event=monitor.observe(j,now,decoded['q'],decoded['v'],decoded['state'],phase[0],index[0]);all_events.append(event)
      if event['decision']=='halt':ev.write(json.dumps(event)+'\n')
      if event['decision']=='halt':faults.append(event)
     elif 1<=i<=7 and d[:7]!=b'\xff'*7:decoded=decode_command(d,v,t);kind='command'
    if decoded is not None:
     row.update(kind=kind,joint=j,decoded=decoded)
     with lock:
      latest[kind,j]=(now,decoded);rows.append(row)
      if kind=='actual':
       history=holding_history[j];history.append((now,phase[0],decoded['q']))
       while history and now-history[0][0]>10.1:history.popleft()
    raw_rows.append(row)
  except Exception as e:faults.append({'receiver_error':repr(e)})
 kin=SerialChainKinematics.from_urdf_file(ROOT/'generated/v10_bimanual_stock_gravity.urdf','left');th=threading.Thread(target=recv);th.start();path=np.array([r['q'] for r in p['samples']]);initial=np.array(p['start_actual']);lower=kin.lower_bounds.copy();latched=[True];sent=None;report={'completed':False,'fault':None,'trajectory_commands':0,'automatic_disable':False,'pid':loaded[0],'plan_sha256':a.approved_sha256}
 def check(expected=None):
  if faults:raise RuntimeError('Receiver monitor: '+json.dumps(faults[0]))
  now=time.monotonic()
  with lock:snap=dict(latest)
  qs=[];refs=[]
  for j in range(1,8):
   assert ('actual',j) in snap and ('command',j) in snap,'Incomplete feedback/command'
   tf,b=snap['actual',j];tc,c=snap['command',j];assert now-tf<.1 and now-tc<.1,'Stale feedback/command';assert b['state']==1
   assert [c['kp_code'],c['kd_code'],c['v_code'],c['ff_code']]==[KP[j-1],KD[j-1],2047,2047],'Gain/vref/FF changed'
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
  now=time.monotonic()
  with lock:history={j:list(h) for j,h in holding_history.items()}
  for j,h in history.items():
   b=[r for r in h if r[1]==holding_phase and r[0]>=now-10]
   assert len(b)>800 and b[-1][0]-b[0][0]>9.8,'Insufficient hold evidence'
   assert max(r[2] for r in b)-min(r[2] for r in b)<.003,'Hold drift: '+holding_phase+' J'+str(j)
 try:
  time.sleep(.15);startpre=time.monotonic()
  while time.monotonic()-startpre<3:check(np.array(p['start_reference']));time.sleep(.02)
  q,ref=check(np.array(p['start_reference']));assert [intended_position_code(q) for q in ref]==[intended_position_code(q) for q in p['start_reference']];assert max(abs(q-initial))<.003,'Actual start drifted'
  with lock:pre=[r for r in rows if r['kind']=='actual' and r['t']>=startpre]
  for j in range(1,8):
   b=[r['decoded']['q'] for r in pre if r['joint']==j];assert np.ptp(b)<.003,'Not stationary before Y'
  with (a.plan.parent/'execution_claim.json').open('x') as claim:json.dump({'plan_sha256':a.approved_sha256,'claimed_at_wall_ns':time.time_ns()},claim)
  phase[0]='initial_hold';start=time.monotonic();previous=start
  for sample in p['samples']:
   deadline=start+sample['t'];delay=deadline-time.monotonic()
   if delay>0:time.sleep(delay)
   now=time.monotonic();assert now-deadline<.06 and now-previous<.06,'Publisher scheduling gap';previous=now
   if sample['phase']!=phase[0] and phase[0].endswith('hold'):stationary(phase[0])
   phase[0]=sample['phase']
   check(np.array(p['start_reference']) if sent is None else sent)
   msg=Float64MultiArray();msg.data=[stable_position_command(q) for q in sample['q']];pub.publish(msg);sent=np.array(sample['q']);report['trajectory_commands']+=1
  stationary('final_hold');report['completed']=True;report['motion_end_t']=time.monotonic();phase[0]='independent_hold';holdstart=time.monotonic()
  while time.monotonic()-holdstart<10:check(sent);time.sleep(.02)
  with lock:tail=[r for r in rows if r.get('kind')=='actual' and r['t']>=holdstart]
  stats={}
  for j in range(1,8):
   b=[r['decoded']['q'] for r in tail if r['joint']==j];stats[str(j)]={'span':float(np.ptp(b)),'end':b[-1],'stationary':bool(np.ptp(b)<.003)}
  report['independent_hold']=stats;report['hold_passed']=all(x['stationary'] for x in stats.values());report['final_actual'],report['final_reference']=[x.tolist() for x in check(sent)]
 except Exception as e:
  report['fault']=repr(e);phase[0]='abort_hold';end=time.monotonic()+12
  while time.monotonic()<end:time.sleep(.05)
  with lock:snap=dict(latest)
  report['last_feedback']={str(j):snap.get(('actual',j)) for j in range(1,8)};report['last_commands']={str(j):snap.get(('command',j)) for j in range(1,8)}
 finally:
  done.set();th.join(1);assert not th.is_alive();bus.close();
  for row in raw_rows:trace.write(json.dumps(row)+'\n')
  trace.close();ev.close();checklog.close();
  (a.output/'all_monitor_events.json').write_text(json.dumps(all_events));(a.output/'outcome.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));node.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
