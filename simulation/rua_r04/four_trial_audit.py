"""Post-run evidence join, including original inference service disposition."""
import json,os
from pathlib import Path
from hashlib import sha256

ROOT=Path(os.environ['OPENARM_SIM_ROOT'])
TRIALS=[('A07','1e5e12232cc747d5b3a50aa15dedb970',0),('A08','eb0d5aa4f1c745a1972c83da9278dc38',1),('A11','dbf569da38b147f49365db7a1be92589',2),('A12','b5133ee0d26142ce894ab97f5b35f1ef',3)]
results=[]
for tag,rid,gpu in TRIALS:
 p=Path('runs')/rid
 read=lambda name:json.loads((p/(name+'.json')).read_bytes())
 ev=read('events');hist=read('history');layer=read('layers')
 calls=ev['calls'];keys=set();tokens=0
 for n in range(len(ev['requests'])):
  req=read(str(n)+'.request');rep=read(str(n)+'.response')
  assert req['profile']=='openarm-g-native' and req.get('max_tokens') is None
  assert req['temperature']==0
  tokens+=(rep.get('usage') or {}).get('total_tokens',0)
  for c in (rep.get('choices') or [{}])[0].get('message',{}).get('tool_calls',[]):
   assert c['id'] not in keys;keys.add(c['id'])
 assert all(c['id'] in keys for c in calls)
 server=ROOT/'R04M-jobs'/f'R04M-SVC08G{gpu}A'/'server'
 stop=json.loads((server/'monitor_stop.json').read_bytes())
 wire={f.stem:f for f in server.glob('*.wire')};responses={f.stem:f for f in server.glob('*.response')}
 assert sorted(wire.keys()-responses.keys())==stop['pending']
 term=ev['termination'];last=read(str(len(ev['requests'])-1)+'.response')
 trace=[]
 if gpu==1:
  assert 'torch.OutOfMemoryError' in (server/'log').read_text()
  assert term=='delivery_unknown'
  trace=['server linear-attention out of memory; not a policy terminal decision']
 if gpu==3:
  assert len(stop['pending'])==1 and term=='delivery_unknown'
  key,=stop['pending']
  original=json.loads(wire[key].read_bytes())
  assert original['client_request_id']==last['client_request_id']
  trace=['client timeout; server generation pending at monitor termination']
  assert last['delivery']=='unknown'
 answer=hist[-1]['content'] if hist[-1]['role']=='assistant' else None
 baseline=read('registration')
 r=dict(tag=tag,run=rid,code=baseline['code'],gpu=gpu,thinking=gpu>=2,requests=len(ev['requests']),tokens_observed=tokens,
        wall_s=ev['wall_s'],sim_s=ev['sim_s'],termination=term,strict=layer['registered'],physical=layer['physical'],
        subscribed=any(c['tool'] in ('watch_camera','watch_pixel') for c in calls),
        read_history=any(c['tool']=='read_watch_images' for c in calls),
        answer=answer,server_end=stop,service_explanation=trace,last_response=last if term=='delivery_unknown' else None)
 results.append(r)
 print(tag,len(ev['requests']),tokens,term,layer['registered'],r['subscribed'],trace)
(Path(os.environ['R04_OUTPUT'])/'summary.json').write_text(json.dumps(results,ensure_ascii=False,indent=2,allow_nan=False))
