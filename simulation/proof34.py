"""Engineering positive: first depth proposal from the recorded J7 request, no score access."""
from liveha import task,sys
from harness01.delegate import Pool,enable
from harness01.live import attach
from pathlib import Path
from backend import put
import json
def read(p):return json.loads(p.read_text())
p=Path('../../../ha/lab/simulation/runs')
d=p/read(p/'HA18f/J7/run.json')['run']
a=json.loads(read(d/'1.response.json')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
t=task('HP','J7')
pool=Pool()
enable(t,'HD',pool)
attach(t,'deterministic')
cfg,*_=t.setup()
s=t.sim_class(cfg)
t.started(s)
e=dict(requests=[],calls=[],termination='engineering')
def call(n,a):
    i=len(e['requests'])
    put(s.run/f'{i}.request.json',dict(tool=n,args=a))
    e['requests'].append({})
    z=t.call(s,n,a,e)
    e['calls'].append(dict(tool=n,args=a,result=z,i=i))
    return z
try:
    a['snapshot_id']=call('get_robot_snapshot',{})['snapshot_id']
    res=call('inspect_regions',a)
    assert call('inspect_regions',a)['cache']
    key=res['providers'][1]['candidates'][0]['id']
    z=call('prepare_grasp_preview',dict(object_id=key))
    rec=call('execute_grasp_attempt',dict(preview_id=z['options'][0]['preview_id'],after_operation=0))
    print(rec['status'])
    try:pool.preview(s,key)
    except ValueError:print('stale rejected')
    else:raise AssertionError('stale')
finally:
    put(s.run/'events.json',e)
    pool.clip.close()
    s.close()
