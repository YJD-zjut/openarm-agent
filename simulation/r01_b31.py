"""B31 deterministic close at B18 pose, conditional vertical lift diagnostic."""
import time
from r01_a11_score import evaluate
import json
from pathlib import Path
import numpy as np
from r01_first import First
from r01_a11 import Local, Session, TOTAL, EXT, pins

class Body(First):
    window46 = True
    worker_flags = ('--d046-375',)

class Replay(Local):
    def __init__(self, arm):
        self.actor_limit = TOTAL['01'] - EXT
        Session.__init__(self, arm, 'reference', 'deterministic', self.actor_limit)

def states(path):
    return [json.loads(l)['state'] for l in (path/'evaluation/trace.jsonl').read_text().splitlines()]


root=Path('../../R01/b31')
root.mkdir()
pins()
arm=Body(dict(fixture14=4102,initial=0))
(root/'run').write_text(str(arm.run))
try:
 session=Replay(arm)
 try:
  session.event('prefix',origin='B18',mode='fixed')
  for i in (0,1):
   cmd=json.loads(Path(f'../../R01/b18/{i}.json').read_text())['original_move']
   result=session.actor(f'prefix{i}','move',cmd)
   if result['status']!='motion_completed':raise RuntimeError(result)
  def states(run):
   return [json.loads(row)['state'] for row in (run/'evaluation/trace.jsonl').read_text().splitlines()]
  previous=Path(Path('../../R01/b18/run').read_text())
  if states(arm.run)!=states(previous):raise RuntimeError('prefix mismatch')
  for tool,args in [('gripper',dict(command='close')),('move',dict(frame='world',xyz_m=[cmd['xyz_m'][0],cmd['xyz_m'][1],cmd['xyz_m'][2]+.1],yaw_world_rad=0))]:
   result=session.actor('ref-'+tool,tool,args)
   (root/(tool+'.json')).write_text(json.dumps(result))
   print(tool,result['status'],result['reason'],result['body']['contact_checks'])
   if result['status']!='motion_completed' or result['body']['contact_checks']['empty']:break
  else:
   evaluate(session,'01',time.monotonic()+120)
 finally:session.close()
finally:arm.close()
