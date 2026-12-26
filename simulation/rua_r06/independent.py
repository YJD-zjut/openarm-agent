"""Independent offline reconciliation. a=M06-PATCH, b=R06-B from RUA-experiments."""
import json,sys
from pathlib import Path
a,b=map(Path,sys.argv[1:])
load=lambda f:json.loads(f.read_bytes())
cases=load(a/'M01-R06PATCH1/result.json')['cases']
assert len(cases)==5
for c in cases:
    rows=load(b/f"M01-R06BDEPTH3/case{c['case']}.json")
    assert len(rows)==c['frames']==35 and len(set(x['state'] for x in rows))==35
    truth=set(c['truth'])
    assert truth <= {x['t'] for x in rows}
    seen=set()
    for x in rows:
        choices=set()
        for view in (x['static'],x['rigid']):
            if view and 2*view['covered']>view['expected']:
                choices.add(view['signed']>0)
        inferred=choices.pop() if len(choices)==1 else None
        assert x['appearance'] is inferred
        if inferred:
            seen.add(x['t'])
    print(c['case'],len(truth),len(set(c['red'])-truth),len(truth-seen),len(seen-truth),
          sum(x['appearance'] is None for x in rows),sum(x['identity'] is None for x in rows))

import tarfile,io,hashlib
import numpy as np
manifest={name:sha for sha,name in (line.split() for line in (b/'I01-R06BALIGN1/join_change_check/manifest.sha256').read_text().splitlines())}
with tarfile.open(b/'M05-R06BJOIN3/reads.tar.xz') as tar:
    files={m.name:tar.extractfile(m).read() for m in tar if m.isfile()}
assert all(hashlib.sha256(data).hexdigest()==manifest[name] for name,data in files.items())
print(len(files),len(manifest))
for i in range(9):
    r=json.loads(files[f'{i}.response.json'])
    assert r['synthetic']=='offline protocol only'
    print(i,[c['function']['name'] for c in r['choices'][0]['message'].get('tool_calls') or []])
assert len(json.loads(files['operations.json']))==1
switch=json.loads(files['4.followup.json'])
assert switch['operation_number']==1 and switch['task'].encode() in files['5.request.json']
p=np.load(io.BytesIO(files['physics.npz']))
t=p['time']
contacts=json.loads(files['contacts.json'])
j=np.searchsorted(t,switch['sim_s'],side='right')-1
pads={f'openarm_right_{s}_finger_collision' for s in ('left','right')}
k=j
while k>=0 and {s for pair in contacts[k] if 'block0' in pair for s in pair if s!='block0'}==pads:
    k-=1
print(j,t[j],t[j]-t[k+1], (p['qpos'][j,-7:-4]-p['qpos'][44,-7:-4])*1000)
