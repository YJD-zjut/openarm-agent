"""Candidate-only deterministic grasp and hold witness with new run identity."""
import json,time
from pathlib import Path
from r01_first import First
from r01_a11 import Local,pins,reference
from r01_a11_score import evaluate
class Body(First):
    window46=True
    worker_flags=('--d046-375',)
marker=Path('../../R01/contact-hold-attempt')
with marker.open('x') as f:print(json.dumps(dict(start=time.time(),profile='candidate-S5',control_cap=375,model_requests=0)),file=f)
expected=pins()
arm=Body(dict(fixture14=3302,initial=0))
with marker.open('a') as f:print(arm.run,file=f)
try:
 session=Local(arm,'S5')
 try:
  if session.current()['locked'] or any(arm.data[k].tolist()!=v for k,v in expected.items()):raise RuntimeError('start mismatch')
  reference(session,'K1W')
  evaluate(session,'K1',time.monotonic()+120)
  print('steps',session.current()['steps'],'run',arm.run,flush=True)
 finally:session.close()
finally:arm.close()
