"""Real archived source check, no physics or model calls."""
from pathlib import Path
from types import SimpleNamespace
import json,sys,copy
import numpy as np
from rua_perception.observation import Identity
from rua_r05m.evidence import window,embodied,EvidenceView
from rua_r04b.review_trial import Review
p=Path(sys.argv[1])
bodies={f.name.split('.')[0]:json.loads(f.read_bytes())['measurement'] for f in p.glob('*.body.json')}
s=SimpleNamespace(cameras_by_id={},snap=None,memory=SimpleNamespace(body=lambda sid:dict(measurement=bodies[sid])))
for sid,b in bodies.items():
 for camera in ('d415','d435'):
  assert (p/(sid+camera+'.png')).is_file()
  s.cameras_by_id[sid,camera]=SimpleNamespace(identity=Identity(sid,sid,camera,b['time_s'],b['frame'],'OpenArm MuJoCo'))
original=copy.deepcopy(bodies)
a=window(s,1,5)
assert len(a['frames'])==2 and all(abs(r['sim_s']-3.675)<1e-6 for r in a['frames'])
assert a['continuous_coverage'] is None and not a['executed']
for row in a['frames']:
 e=embodied(s,row['snapshot_id']);assert e['measurement']['state_id']==row['snapshot_id'] and all(x is None for x in e['estimate'].values())
 assert e['measurement']['finger_slides_m']==bodies[row['snapshot_id']]['finger_slides_m']
 e['measurement']['finger_slides_m'][0]=-999
 assert bodies==original, 'returned measurement aliases archived data'
assert window(s,100,101)['frames']==[]
for args in [(5,1),(float('nan'),2)]:
 try:window(s,*args)
 except ValueError:pass
 else:raise AssertionError('invalid time accepted')
sid=a['frames'][0]['snapshot_id'];bodies[sid]['time_s']+=1
try:embodied(s,sid)
except ValueError:pass
else:raise AssertionError('mismatched capture accepted')
bodies[sid]['time_s']=original[sid]['time_s']
assert bodies==original
base=Review('change').setup();new=EvidenceView('change').setup()
assert base[0]==new[0] and base[2:]==new[2:] and base[1]==new[1][:-2]
print('archived 3.675s dual indices queryable; no image delivery implied, mismatched state refused, old prompt/tools retained')

recorded=Path(sys.argv[2])
rows=[json.loads(l) for l in (recorded/'stream.jsonl').read_text().splitlines() if '"revision"' in l]
by={}
for e in rows:by.setdefault(e['reference'],[]).append(e)
s.subscriptions={k:SimpleNamespace(log=v) for k,v in by.items()};s.run=SimpleNamespace(name=recorded.name)
w=window(s,0,100)
found=[r for r in w['frames'] if r['kind']=='recorded_view']
assert len(found)==len(rows)
assert [(r['reference'],r['revision']) for r in found]==[(r['reference'],r['revision']) for r in sorted(rows,key=lambda r:(r['time_s'],r['snapshot_id'],r['camera']))]
original_run=rows[0]['run'];rows[0]['run']='different'
try:window(s,0,100)
except ValueError:pass
else:raise AssertionError('cross-run archive accepted')
rows[0]['run']=original_run
print('actual subscription revisions included, cross-run refused, no raw image silently delivered',len(found))

s.d=SimpleNamespace(time=.45)
# Use a fresh no-recording view to check the meaning of a pre-action empty query.
one=min(bodies,key=lambda k:bodies[k]['time_s'])
fresh=SimpleNamespace(cameras_by_id={k:v for k,v in s.cameras_by_id.items() if k[0]==one},snap=one,memory=s.memory,d=s.d)
q=window(fresh,1,5)
assert not q['frames'] and q['index_as_of_sim_s']==.45 and q['requested_interval_extends_into_future'] is True
assert q['latest_available_sample_s']<1
print('pre-action empty index explicitly scoped to current time, no future availability assertion')
