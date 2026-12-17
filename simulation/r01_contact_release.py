"""Isolated candidate test: supported grasp then release, no automatic retry."""
import json,time
from pathlib import Path
from r01_first import First
from r01_a11 import Local,pins,ROOT,sha
class Body(First):
    window46=True
    worker_flags=('--d046-375',)
marker=ROOT/'contact-release-attempt'
with marker.open('x') as f:print(json.dumps(dict(start=time.time(),profile='candidate-S5',model_requests=0)),file=f)
expected=pins()
arm=Body(dict(fixture14=3302,initial=0))
with marker.open('a') as f:print(arm.run,file=f)
try:
 session=Local(arm,'S5')
 try:
  if session.current()['locked'] or any(arm.data[k].tolist()!=v for k,v in expected.items()):raise RuntimeError('start mismatch')
  raw=(ROOT/'audit2/3302-0.json').read_bytes()
  if sha(raw)!='a9cd84f03f04de3ecfacc01bd6efbb24f21a92ac2a12234b9bf751ff29c8c9e2':raise ValueError('reference mismatch')
  for i,(wire,_) in enumerate(json.loads(raw)['results'][:3]):
   args=json.loads(wire);r=session.actor('pre'+str(i),'gripper' if 'command' in args else 'move',args)
   print(json.dumps(dict(stage='pre',index=i,reply=r),allow_nan=False),flush=True)
   if r['status']!='motion_completed':raise RuntimeError('preaction failed')
  if not session.current()['contact_checks']['supported']:raise RuntimeError('support unconfirmed')
  r=session.actor('release','gripper',dict(command='open'))
  print(json.dumps(dict(stage='release',reply=r),allow_nan=False),flush=True)
  if r['status']!='motion_completed':raise RuntimeError('release failed')
 finally:session.close()
finally:arm.close()
