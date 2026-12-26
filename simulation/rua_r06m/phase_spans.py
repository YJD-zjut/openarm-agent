"""Read-only impact of phase on contact sequences, preserving historical trace labels."""
import os,sys,json
from hashlib import sha256
from pathlib import Path
import numpy as np
from plan import PADS
from .load_spans import Sample,evidence

out=Path(os.environ['R04_OUTPUT'])
prior=out.parent/'I01-R06PHASE2'
def digest(p):return sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
assert read(prior/'request')['source']=='448473c0bf8355f4526fcdfc4c884703314d7497'
results=[]
for row,path in zip(read(prior/'result.json')['rows'],sys.argv[1:],strict=True):
    root=Path(path)
    assert row['run']==root.name and not row['shifts']['-1']
    for name in ('physics.npz','contacts.json','layout.json'):
        assert digest(root/name)==row['source'][name]
    pairs=read(root/'contacts.json')
    with np.load(root/'physics.npz',allow_pickle=False) as ar:
        t=ar['time']
        xyz=ar['qpos'][:,18:21]
    events=root/'events.json'
    end=read(events)['sim_s'] if events.exists() else t[-1]
    n=int(np.searchsorted(t,end+1e-9,side='right'))
    changes={x['index']:x for x in row['changes']}
    assert n and len(t)==row['states']==len(pairs)
    assert sorted(changes)==[v['i'] for v in row['shifts']['0']]
    record=dict(run=root.name,end_s=end,included=n,excluded=len(t)-n,
                events_sha256=digest(events) if events.exists() else None)
    for kind in ('trace','position'):
        samples=[]
        for i in range(n):
            edges=pairs[i]
            if i in changes:
                assert changes[i]['t']==t[i]
                edges=[e[:2] for e in changes[i][kind]]
            names={a for e in edges if 'block0' in e for a in e}-{'block0'}
            samples.append(Sample(root.name,'block0',i,t[i],'front_table' in names,
                frozenset(PADS&names),tuple(sorted(names-PADS-{'front_table'})),tuple(xyz[i])))
        series=evidence(samples,PADS)
        record[kind]=series
        print(root.name[:4],kind,n,len(t)-n,
              [(round(r['start_s'],3),round(r['end_s'],3)) for r in series if r['state']=='bilateral_off_table'],
              series[-1]['state'],round(series[-1]['start_s'],3),flush=True)
    results.append(record)
(out/'result.json').write_text(json.dumps(dict(prior_sha256=digest(prior/'result.json'),runs=results),allow_nan=False))
