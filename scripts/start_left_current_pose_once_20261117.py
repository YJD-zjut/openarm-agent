"""Finite left-only low-pose activation; no trajectory, no auto retry/disable."""
import argparse,json,time,threading,socket,struct,hashlib,subprocess
from pathlib import Path
import rclpy
from controller_manager_msgs.srv import ListHardwareComponents,SetHardwareComponentState
from analyze_mit_tracking_offline import decode_command,decode_feedback
ROOT=Path(__file__).resolve().parents[1]
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--execute',action='store_true');ap.add_argument('--expected-snapshot',type=Path,required=True);ap.add_argument('--output',type=Path,required=True);a=ap.parse_args();assert a.execute and not a.output.exists();a.output.mkdir()
 manifest=json.loads((ROOT/'generated/stage3_left_comparison_20261111/staging/manifest.json').read_text());lib=manifest['library'];assert hashlib.sha256(Path(lib).read_bytes()).hexdigest()==manifest['library_sha256']
 proc=[p for p in Path('/proc').glob('[0-9]*/maps') if p.exists() and p.stat().st_uid==__import__('os').getuid()]
 loaded=[]
 for p in proc:
  try:
   if lib in p.read_text():loaded.append(int(p.parent.name))
  except (OSError,PermissionError):pass
 assert len(loaded)==1,loaded
 rclpy.init();node=rclpy.create_node('left_comparison_start_once');rows=[];stop=threading.Event();lock=threading.Lock();f=(a.output/'raw.jsonl').open('x',buffering=1)
 bus=socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW);bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1);bus.bind(('can1',));bus.settimeout(.05)
 def receive():
  while not stop.is_set():
   try:p=bus.recv(72)
   except socket.timeout:continue
   i=struct.unpack_from('=I',p)[0]&0x1fffffff;d=p[8:8+p[4]];r={'t':time.monotonic(),'id':i,'raw':d.hex()}
   if len(d)==8:
    j=i-16 if 17<=i<=23 else i
    if 1<=j<=7:
     v,t=(45,54) if j<=2 else (10,28) if j<=4 else (30,10)
     if 17<=i<=23 and d[0]&15==j and not (d[1]==0 and d[2] in (0x33,0x55)):r.update(kind='fb',joint=j,**decode_feedback(d,v,t,j))
     elif 1<=i<=7 and d[:7]!=b'\xff'*7:r.update(kind='cmd',joint=j,**decode_command(d,v,t))
   with lock:rows.append(r)
   f.write(json.dumps(r)+'\n')
 th=threading.Thread(target=receive);th.start();report={'trajectory_sent':False,'automatic_disable':False,'pid':loaded[0],'passed':False}
 def call(typ,name,req=None):
  c=node.create_client(typ,'/controller_manager/'+name);assert c.wait_for_service(timeout_sec=5);fu=c.call_async(req or typ.Request());rclpy.spin_until_future_complete(node,fu,timeout_sec=10);assert fu.done() and fu.result() is not None;return fu.result()
 def states():return {x.name:x.state.label for x in call(ListHardwareComponents,'list_hardware_components').component}
 def trans(label):
  q=SetHardwareComponentState.Request();q.name='openarm_left_hardware_interface';q.target_state.label=label;r=call(SetHardwareComponentState,'set_hardware_component_state',q);assert r.ok and r.state.label==label
 def snap():
  with lock:return list(rows)
 try:
  assert states()=={'openarm_left_hardware_interface':'unconfigured'};trans('inactive');time.sleep(.3);data=snap();q=[]
  for j in range(1,8):
   b=[r for r in data if r.get('kind')=='fb' and r['joint']==j];assert b and b[-1]['state']==0 and time.monotonic()-b[-1]['t']<.2;assert max(x['q'] for x in b)-min(x['q'] for x in b)<.003;q.append(b[-1]['q'])
  snapshot=json.loads(a.expected_snapshot.read_text());expected=snapshot['feedback']
  import xml.etree.ElementTree as ET
  tree=ET.parse(ROOT/'generated/v10_bimanual_stock_gravity.urdf')
  for j,value in enumerate(q,1):
   assert expected[str(j)]['state']==0 and abs(value-expected[str(j)]['q_rad'])<.003,'Current pose differs from reviewed snapshot'
   limit=tree.find(f"./joint[@name='openarm_left_joint{j}']/limit")
   assert float(limit.get('lower'))<=value<=float(limit.get('upper')),'Actual joint outside URDF limits'
  # Left inactive guard deliberately sends no MIT command before enable.
  assert not any(r.get('kind')=='cmd' for r in data)
  report['pre_enable_q']=q;trans('active');start=time.monotonic();anchor=None
  while time.monotonic()-start<24:
   time.sleep(.03);data=snap();now=time.monotonic()
   for j in range(1,8):
    b=next((r for r in reversed(data) if r.get('kind')=='fb' and r['joint']==j),None);assert b and now-b['t']<.1 and b['state']==1;assert abs(b['q']-q[j-1])<.03;assert abs(b['v'])<.35
    c=next((r for r in reversed(data) if r.get('kind')=='cmd' and r['joint']==j),None);assert c and now-c['t']<.1;assert c['kp_code']==[540,540,495,475,108,163,108][j-1] and c['kd_code']==[2293,2129,1638,1474,655,573,491][j-1];assert c['v_code']==2047 and c['ff_code']==2047;assert abs(c['q']-q[j-1])<.001
   if now-start>1:
    refs=[next(r['q'] for r in reversed(data) if r.get('kind')=='cmd' and r['joint']==j) for j in range(1,8)]
    if anchor is None:anchor=refs
    assert refs==anchor
  report['independent_last10s']={}
  for j in range(1,8):
   b=[r for r in data if r.get('kind')=='fb' and r['joint']==j and r['t']>=start+14];span=max(r['q'] for r in b)-min(r['q'] for r in b);report['independent_last10s'][str(j)]={'span':span,'end':b[-1]['q']};assert span<.003
  report.update(passed=True,reference=anchor,states=states())
 except Exception as e:report['error']=repr(e);raise
 finally:
  stop.set();th.join(1);bus.close();f.close();(a.output/'result.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2));node.destroy_node();rclpy.shutdown()
if __name__=='__main__':main()
