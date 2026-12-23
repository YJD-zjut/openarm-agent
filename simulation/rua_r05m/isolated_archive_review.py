"""Independent fixed methods, real archived pixels; explicit stub outer session."""
import ast,base64,copy,hashlib,io,json,os,subprocess,tempfile,time
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PIL import Image

def main(cache,packet):
 ref='f81dc4a321fee38ab82e1287435bcd6b8c38bb0c';hashes={}
 scope=dict(Path=Path,np=np,hashlib=hashlib,io=io,time=time,json=json,Image=Image,base64=base64)
 def load(name,names):
  raw=subprocess.check_output(['git','-c','gc.auto=0','-C',cache,'show',ref+':simulation/'+name]);hashes[name]=hashlib.sha256(raw).hexdigest()
  tree=ast.parse(raw);nodes=[x for x in tree.body if isinstance(x,(ast.FunctionDef,ast.ClassDef)) and x.name in names]
  assert len(nodes)==len(names);exec(compile(ast.Module(body=nodes,type_ignores=[]),name,'exec'),scope)
 class Base:
  @property
  def model_tools(self):return [{'function':{'name':'last_receipt'}}]
  def actor(self,cid,name,a):return dict(status='not_started',dispatched=False,marker='stub outer isolation')
 scope['Session']=Base;scope['tool']=lambda name,description,properties,required:dict(function=dict(name=name,description=description,parameters=dict(properties=properties,required=required)))
 load('r04_event.py',{'tap','read_live'});load('r02_live.py',{'message'});load('rua_r05/sensors.py',{'SensorSession'})
 cls=scope['SensorSession'];outputs=[]
 with tempfile.TemporaryDirectory() as td:
  p=Path(td);(p/'r05-frame-225.npz').write_bytes(Path(packet).read_bytes());s=cls();s.arm=SimpleNamespace(run=p)
  s.seen=set();s.source='independent archive review';s.snapshot=None;s.unknown=s.readonly=True;s.diagnostic={'physical_stop':'not established'};s.event=lambda *a,**k:None
  assert [x['function']['name'] for x in s.model_tools]==['last_receipt','sensor_history']
  assert s.actor('index','sensor_history',{})['steps']==[225]
  r=s.actor('pixels','sensor_history',{'step':225});assert r['status']=='read' and not r['action_snapshot']
  with np.load(packet,allow_pickle=False) as z:
   for cam,item in zip(('agentview','robot0_eye_in_hand'),[x for x in s.extra['content'] if x['type']=='image_url']):
    rgb=np.asarray(Image.open(io.BytesIO(base64.b64decode(item['image_url']['url'].split(',')[1]))));assert np.array_equal(rgb,z[cam]);outputs.append(dict(camera=cam,rgb_sha256=hashlib.sha256(rgb.tobytes()).hexdigest()))
  assert s.extra['content'][0]['text'].startswith('Historical only.')
  for i,a in enumerate(({'step':True},{'step':-1},{'step':226},{'live':True})):
   bad=s.actor('bad'+str(i),'sensor_history',a);assert bad['status']=='not_started' and not bad['dispatched']
  (p/'r05-frame-226.npz').write_bytes(Path(packet).read_bytes())
  assert s.actor('misnamed','sensor_history',{'step':226})['status']=='not_started'
  try:s.actor('pixels','sensor_history',{'step':225})
  except ValueError:pass
  else:raise AssertionError('duplicate accepted')
  assert s.actor('move','move',{})['marker']=='stub outer isolation'
  assert s.unknown and s.readonly and s.snapshot is None and s.diagnostic=={'physical_stop':'not established'}
 out=dict(contributor='Monitor',peer_fixed=ref,sources=hashes,original_packet_sha256=hashlib.sha256(Path(packet).read_bytes()).hexdigest(),pixels=outputs,archive_read_under_diagnostic=True,isolation_state_preserved=True,model_calls=0,physical_integrations=0,scope='Actual fixed sensor methods/read_live/message and real S024225 bytes; outer Session/tool constructors deliberately stubbed. Does not certify inherited dispatch handling, shared end-to-end integration, actual cross-host receipt clock, S02635 bytes, model use or recovery permission. Local read timestamp is not original publish or delivery time. No new physical observation.')
 Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(out,indent=2));print('fixed isolated archive methods preserve real pixels and state; outer-dispatch scope explicitly limited')
if __name__=='__main__':
 import sys
 main(*sys.argv[1:])
