"""New isolated session. Original K1 artifacts remain untouched."""
import json,time,urllib.request
from pathlib import Path
from r01_first import First
from r01_a11 import Local,pins,trial,TASK
from r01_a11_score import evaluate
import r01_a11
from r01_api import pose

original_view = r01_a11.view

def axis_view(session):
    v = original_view(session)
    quat = json.loads(v['content'][0]['text'])['body']['quat']
    vector = pose(quat).apply([0,0,1]).tolist()
    v['content'].append(dict(type='text', text='Coordinate information at this observation: one metre along positive local TCP Z corresponds to the following world XYZ displacement in metres: ' + json.dumps(vector)))
    return v

# Scoped to this standalone experiment process.
r01_a11.view = axis_view

class Body(First):
    window46=True
    worker_flags=('--d046-375',)
marker=Path('../../R01/b15-attempt')
model=json.load(urllib.request.urlopen('http://127.0.0.1:11439/v1/models',timeout=5))
if not any(x['id']=='qwen4' and x['status']['value']=='loaded' and x['meta']['n_ctx']==32768 for x in model['data']):raise RuntimeError('model identity')
expected=pins()
with marker.open('x') as f:print(json.dumps(dict(start=time.time(),profile='candidate-S5',model='qwen4')),file=f)
arm=Body(dict(fixture14=4102,initial=0))
with marker.open('a') as f:print(arm.run,file=f)
try:
 session=Local(arm,'S5')
 try:
  if session.current()['locked'] or session.current()['steps']!=10:raise RuntimeError('invalid fresh state')
  trial(session,'Pick up the slender dark brown bottle with the red cap and keep holding it.',time.monotonic()+900)
  evaluate(session,'01',time.monotonic()+120)
  print('steps',session.current()['steps'],'run',arm.run,flush=True)
 finally:session.close()
finally:arm.close()
