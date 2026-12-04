#!/usr/bin/env python3
"""Two known RO reads only, no motion, no restart, no retry. Existing driver keeps control."""
import argparse,hashlib,json,math,socket,struct,time,os
from pathlib import Path
from watch_encoder_static_candidate import StaticWatch,OBS
ROOT=Path(__file__).resolve().parents[1]
def request(rid):
 if rid not in (16,19):raise ValueError('Only J4 NPP/Flux read permitted')
 return bytes([4,0,0x33,rid,0,0,0,0])
def decode(data,rid):
 if len(data)!=8 or data[:4]!=bytes([4,0,0x33,rid]):return None
 v=struct.unpack('<I' if rid==16 else '<f',data[4:])[0]
 if not math.isfinite(v):raise RuntimeError('Nonfinite constant')
 return v
ap=argparse.ArgumentParser();ap.add_argument('--self-test',action='store_true');ap.add_argument('--execute',action='store_true');ap.add_argument('--output',type=Path);a=ap.parse_args()
if a.self_test:
 assert decode(bytes([4,0,0x33,16])+struct.pack('<I',14),16)==14
 assert abs(decode(bytes([4,0,0x33,19])+struct.pack('<f',.003),19)-.003)<1e-8
 assert decode(bytes([3,0,0x33,19])+struct.pack('<f',.003),19) is None
 for rid in [1,3,33,80,81,255]:
  try:request(rid)
  except ValueError:continue
  raise RuntimeError('Read whitelist failed')
 print('PASS offline: exactly two read-only J4 packets, strict matching, int/float decoding. No CAN opened.');raise SystemExit(0)
if not a.execute or not a.output:ap.error('--execute and unique --output required')
m=json.load(open(ROOT/'generated/stage3_encoder_observer_20261109/staging/manifest.json'));lib=m['library'];assert hashlib.sha256(Path(lib).read_bytes()).hexdigest()==m['library_sha256'];loaded=[]
for p in Path('/proc').glob('[0-9]*/maps'):
 try:
  if lib in p.read_text():loaded.append(int(p.parent.name))
 except (OSError,PermissionError):pass
assert len(loaded)==1,'Existing exact driver required, no restart here'
a.output.mkdir(parents=True,exist_ok=False);report={'driver_pid':loaded[0],'only_readonly_parameter_queries':True,'motion_enable_disable_zero_save_writes':0,'max_queries':2,'queries_sent':0,'results':{},'fault':None};watch=StaticWatch();latest={};result=None
try:
 with (a.output/'raw_can.jsonl').open('x',buffering=1) as raw,socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as rx,socket.socket(socket.AF_CAN,socket.SOCK_RAW,socket.CAN_RAW) as tx:
  for s in [rx,tx]:s.setsockopt(socket.SOL_CAN_RAW,socket.CAN_RAW_FD_FRAMES,1);s.bind(('can0',))
  rx.settimeout(.005)
  def receive():
   try:p=rx.recv(72)
   except socket.timeout:return None
   now=time.monotonic();ident,size=struct.unpack_from('=IB',p);data=p[8:8+size];raw.write(json.dumps({'t':now,'id':ident,'data':data.hex()})+'\n');watch.feed(ident,data,now)
   if OBS.classify_reply(ident,data)=='feedback':latest[ident-16]={'t':now,'state':data[0]>>4,'code':int.from_bytes(data[1:3],'big')}
   if watch.fault:raise RuntimeError(watch.fault)
   return now,ident,data
  end=time.monotonic()+1
  while time.monotonic()<end:receive()
  watch.check_fresh(time.monotonic());assert watch.fault is None,watch.fault
  for rid in [16,19]:
   watch.check_fresh(time.monotonic());assert watch.fault is None,watch.fault;assert latest[4]['state']==1
   packet=request(rid);before=dict(latest[4]);begin=time.monotonic();sent=tx.send(struct.pack('=IBB2x64s',0x7ff,8,1,packet));assert sent==72;report['queries_sent']+=1;reply=None;after=None;echo=False;deadline=begin+.1
   while time.monotonic()<deadline:
    item=receive()
    if not item:continue
    stamp,ident,data=item
    if ident==0x7ff and data==packet:echo=True
    if ident==20:
     value=decode(data,rid)
     if value is not None:reply={'t':stamp,'value':value,'raw':data.hex()}
     elif reply and OBS.classify_reply(ident,data)=='feedback':after=dict(latest[4]);break
   if not reply or not after:raise RuntimeError(f'No matching reply + following normal feedback forRID{rid}; no retry')
   report['results'][str(rid)]={'request_hex':packet.hex(),'sent_t':begin,'reply':reply,'after':after,'before':before,'request_echo_observed':echo}
  end=time.monotonic()+1
  while time.monotonic()<end:receive()
  watch.check_fresh(time.monotonic());assert watch.fault is None,watch.fault
  report['post_read_static_pass']=True
except Exception as e:
 report['fault']=str(e)
finally:
 report['stationary_extrema_codes']=watch.extrema;(a.output/'outcome.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if report['fault']:raise SystemExit(1)
