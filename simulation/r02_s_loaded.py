"""One historical B9 fixed command prefix plus explicit loaded pose maintenance."""
import json,sys,time,hashlib
from pathlib import Path
from r02_fixed import Body
from r02_s_session import Candidate
from r01_a11 import pins
from r01_a11_score import evaluate

def run():
 pins();path=Path('../../R01/b9/events.jsonl');raw=path.read_bytes()
 actions=[x['intent'] for x in map(json.loads,raw.splitlines()) if x['kind']=='decision' and x['intent']['name']!='_evaluation']
 a=Body(dict(fixture14=4102,initial=0))
 try:
  s=Candidate(a,'S5')
  try:
   s.source='replay';s.event('s03_loaded_protocol',source_sha256=hashlib.sha256(raw).hexdigest(),hold=dict(reference='last_target',steps=12),autonomous=False)
   for i,intent in enumerate(actions):
    args=dict(intent['args'])
    if 'snapshot_id' in args:args['snapshot_id']=s.snapshot['snapshot_id']
    r=s.actor('historical'+str(i),intent['name'],args)
    if r['status'] not in ('read','motion_completed'):print(json.dumps(r),flush=True);return
   r=s.actor('maintain','maintain_pose',dict(reference='last_target',steps=12));print(json.dumps(r),flush=True)
   if r['status']=='motion_completed':evaluate(s,'K1',time.monotonic()+120)
  finally:s.close()
 finally:a.close()
if __name__=='__main__':run()
