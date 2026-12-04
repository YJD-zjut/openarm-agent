"""Independent passive receiver/monitor. Live mode never transmits CAN frames.
Replay mode opens no CAN socket. Publisher and receiver have separate Python GILs.
"""
import argparse,gc,json,select,socket,struct,subprocess,sys,time
from pathlib import Path
from collections import deque
from analyze_mit_tracking_offline import decode_command,decode_feedback
from mit_reviewed_speed_policy import ReviewedSpeedMonitor
from collect_can_dual_timestamps import ancillary_timestamp
PHASES={'raise','preflight','initial_hold','forward5','forward5_hold','forward20','end20_hold','return5','return5_hold','return0','final_hold','independent_hold','abort_hold'}

class Watch:
 def __init__(self):
  self.monitor=ReviewedSpeedMonitor();self.latest={};self.history={j:deque() for j in range(1,8)};self.rows=[];self.events=[];self.fault=None;self.count=0
 def feed(self,row):
  self.count+=1
  if row.get('can_flags',0):self.fault=self.fault or {'reason':'CAN frame flags/error'}
  i=row['id'];d=bytes.fromhex(row['data']);j=i-16 if 17<=i<=23 else i;decoded=kind=None
  if row.get('rxq_drop_count',0):self.fault=self.fault or {'reason':'CAN RX queue overflow'}
  if len(d)==8 and 1<=j<=7:
   v,t=(45,54) if j<=2 else (10,28) if j<=4 else (30,10)
   if 17<=i<=23 and d[0]&15==j and not(d[1]==0 and d[2] in (0x33,0x55)):
    decoded=decode_feedback(d,v,t,j);kind='actual';e=self.monitor.observe(j,row['t'],decoded['q'],decoded['v'],decoded['state'],row['phase'],self.count)
    if e['decision'] in ('halt','record_review'):self.events.append(e)
    if e['decision']=='halt':self.fault=self.fault or e
    h=self.history[j];h.append((row['t'],row['phase'],decoded['q']))
    while h and row['t']-h[0][0]>10.1:h.popleft()
   elif 1<=i<=7 and d[:7]!=b'\xff'*7:decoded=decode_command(d,v,t);kind='command'
  if decoded is not None:self.latest[f'{kind}_{j}']=[row['t'],decoded];row.update(kind=kind,joint=j,decoded=decoded)
  self.rows.append(row)
  if self.count>260000:raise RuntimeError('Finite receive record bound exceeded')
 def snapshot(self,phase):
  windows={}
  for j,h in self.history.items():
   b=[r for r in h if r[1]==phase]
   if b:windows[str(j)]={'span':max(r[2] for r in b)-min(r[2] for r in b),'duration':b[-1][0]-b[0][0],'n':len(b),'end':b[-1][2]}
  return {'snapshot_t':time.monotonic(),'latest':self.latest,'window_phase':phase,'windows':windows,'fault':self.fault,'frames':self.count}

def worker(a):
 ipc=socket.socket(fileno=a.fd);ipc.setblocking(False);out=a.output;out.mkdir(exist_ok=False);critical=(out/'critical_events.jsonl').open('x',buffering=1);watch=Watch();phase='preflight';bus=None;replay=None;replay_index=0;pending=None;started=time.monotonic();lastpush=0.;oldfault=None;normal=False;error=None
 # Finite receive section: no cyclic GC scan of imported graphs or retained records.
 gc.collect();gc_was_enabled=gc.isenabled();gc.disable()
 try:
  if a.replay:
   replay=[json.loads(l) for l in a.replay.open()];origin=replay[0].get('t',replay[0].get('host_monotonic_ns',0)/1e9);started=time.monotonic()
  else:
   bus=socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW);bus.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1);bus.setsockopt(socket.SOL_SOCKET,64,1);bus.setsockopt(socket.SOL_SOCKET,40,1);bus.bind((a.bus,));bus.setblocking(False)
  while time.monotonic()-started<160:
   timeout=.005
   if replay and replay_index<len(replay):
    nextrow=replay[replay_index];st=nextrow.get('t',nextrow.get('host_monotonic_ns',0)/1e9);timeout=max(0.,min(.005,(st-origin)*a.replay_scale-(time.monotonic()-started)))
   ready=select.select([ipc]+([bus] if bus else []),[],[],timeout)[0]
   if ipc in ready:
    data=ipc.recv(1024)
    if not data:raise RuntimeError('Publisher IPC disconnected')
    msg=json.loads(data)
    if msg=={'stop':True}:normal=True;break
    assert set(msg)=={'phase'} and msg['phase'] in PHASES;phase=msg['phase']
   row=None
   if bus and bus in ready:
    f,anc,flags,address=bus.recvmsg(72,socket.CMSG_SPACE(16)+socket.CMSG_SPACE(4));now=time.monotonic();wall=time.time_ns();kernel,drops=ancillary_timestamp(anc,flags);i,size=struct.unpack_from('=IB',f);row={'t':now,'phase':phase,'id':i&0x1fffffff,'can_flags':i&0xe0000000,'data':f[8:8+size].hex(),'host_wall_ns':wall,'kernel_realtime_ns':kernel,'rxq_drop_count':drops}
   if replay and replay_index<len(replay):
    r=replay[replay_index];stamp=r.get('t',r.get('host_monotonic_ns',0)/1e9)
    if time.monotonic()-started>=(stamp-origin)*a.replay_scale:
     row=dict(r);row.update(t=time.monotonic(),phase=phase,replay_source_t=stamp,simulation=True);replay_index+=1
   if row is not None:watch.feed(row)
   if watch.fault is not None and watch.fault is not oldfault:critical.write(json.dumps(watch.fault)+'\n');oldfault=watch.fault
   now=time.monotonic()
   if now-lastpush>=.02:
    pending=json.dumps(watch.snapshot(phase)).encode();lastpush=now
   if pending is not None:
    try:ipc.send(pending);pending=None
    except BlockingIOError:pass # Latest snapshot replaces old pending; source stamps remain unchanged.
   if replay and replay_index==len(replay):
    # Keep last snapshot available until explicit stop; no new simulated packets.
    pass
  else:raise RuntimeError('Finite receiver duration expired')
 except Exception as e:
  error=repr(e);watch.fault=watch.fault or {'reason':'Receiver exception','error':error};critical.write(json.dumps(watch.fault)+'\n')
  try:ipc.send(json.dumps(watch.snapshot(phase)).encode())
  except OSError:pass
 finally:
  if bus:bus.close()
  critical.close();ipc.close()
  with (out/'raw_can.jsonl').open('x') as f:
   for r in watch.rows:f.write(json.dumps(r)+'\n')
  (out/'review_events.json').write_text(json.dumps(watch.events));(out/'receiver_outcome.json').write_text(json.dumps({'normal_stop':normal,'error':error,'fault':watch.fault,'frames':watch.count,'CAN_sends':0,'simulation':bool(a.replay),'cyclic_GC_deferred_only_during_finite_receive':True,'final_snapshot':watch.snapshot(phase)},indent=2))
  if gc_was_enabled:gc.enable()

class Receiver:
 def __init__(self,output,replay=None,replay_scale=1.,bus='can1'):
  if bus not in ('can0','can1'):raise ValueError('Unsupported CAN interface')
  self.ipc,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET);self.ipc.setblocking(False);self.last=None;self.phase='preflight';self.output=Path(output)
  cmd=[sys.executable,str(Path(__file__).resolve()),'--fd',str(child.fileno()),'--output',str(output),'--bus',bus]
  if replay:cmd+=['--replay',str(replay),'--replay-scale',str(replay_scale)]
  self.process=subprocess.Popen(cmd,pass_fds=(child.fileno(),),start_new_session=True);child.close()
 def snapshot(self):
  for _ in range(64):
   try:data=self.ipc.recv(65536)
   except BlockingIOError:break
   if not data:raise RuntimeError('Receiver IPC closed')
   self.last=json.loads(data)
  if self.process.poll() is not None:raise RuntimeError('Receiver process exited')
  if self.last is None:raise RuntimeError('Receiver not ready')
  if time.monotonic()-self.last['snapshot_t']>.1:raise RuntimeError('Receiver snapshot stale')
  return self.last
 def set_phase(self,phase):
  assert phase in PHASES
  if phase!=self.phase:self.ipc.send(json.dumps({'phase':phase}).encode());self.phase=phase
 def close(self):
  try:self.ipc.send(b'{"stop":true}')
  except OSError:pass
  try:self.process.wait(timeout=20)
  except subprocess.TimeoutExpired:self.process.terminate();self.process.wait(timeout=3)
  self.ipc.close()
if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('--fd',type=int,required=True);ap.add_argument('--output',type=Path,required=True);ap.add_argument('--bus',choices=['can0','can1'],default='can1');ap.add_argument('--replay',type=Path);ap.add_argument('--replay-scale',type=float,default=1.);a=ap.parse_args();assert .01<=a.replay_scale<=1;worker(a)
