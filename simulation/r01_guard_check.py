"""Secondary audit. Retain the original records and reconstruct stage boundaries."""
from pathlib import Path
import json,gzip
import numpy as np
from r01_api import resolve
base=Path('../../R01')
root=base/'guard/release'
s=dict(status='confirmed',locked=False,id='s',eef=[0,0,.2],base_z=0.,surface=0.)
o=json.loads((base/'lift08/release/3302-0.json').read_text())['preview']['options'][0]
req=dict(frame='world',xyz_m=o['contact_m'],yaw_world_rad=float(np.float64(o['yaw_rad'])))
assert resolve(req,s)['xyz']==o['contact_m']
for invalid in (True,None,'1',float('inf'),float('nan'),4.0):
    try:resolve(dict(req,yaw_world_rad=invalid),s)
    except ValueError:continue
    raise AssertionError(invalid)
print('3302 numeric boundary; 6 invalid inputs rejected')
for p in sorted(root.glob('*-shadow.json')):
    key=p.name[:6];old=json.loads((base/'lift08/release'/f'{key}.json').read_text())
    d=json.loads(p.read_text());phases={}
    for i,j,_,status,names,geom in d['events']:
        at=d['steps'] if j==-1 else i
        phase=next(label for label,r in zip(('approach','descent','close','carry','hold'),old['results']) if at<=r['steps'])
        phases.setdefault(phase,set()).add(status)
        assert (phase in ('close','carry','hold'))==(status=='compatible')
    print(key,{k:sorted(v) for k,v in phases.items()})
for p in sorted(root.glob('3501-0-???.gz')):
    with gzip.open(p) as f:rows=json.load(f)
    if p.stem.endswith('000'):prefix=rows[:50]
    assert all(a['state']==b['state'] for a,b in zip(prefix,rows))
    assert all(r['samples']==25 for r in rows)
    assert all(r['u'][6]==-1 for r in rows[:50])
    print(p.stem,'same 50-step prefix, 25 substeps per step')
