"""Run offline only on the two original E01/E02 archives, plus isolated controls."""
from pathlib import Path
import hashlib, io, json, os, sys
from dataclasses import replace
import numpy as np
from plan import PADS
from rua_r06m.load_spans import Sample, evidence, policy_contact

out = Path(os.environ['R04_OUTPUT'])
assert __debug__
pads = frozenset(PADS)
a = Sample('control', 'x', 0, 0., False, pads, (), (0.,0.,0.))
b = replace(a, index=1, time=.01, xyz=(.1,0.,0.))
def spans(*rows):
    return evidence(rows,pads)
assert spans(a)[0]['elapsed_s'] == 0
assert spans(a,b)[0]['delta_m'] == [.1,0.,0.]
assert spans(a,replace(b,index=2))[1]['missing_before'] == 1
assert spans(replace(a,table=None))[0]['state'] == 'unknown'
assert spans(replace(a,other=('edge',)))[0]['state']=='other_contact'
assert spans(replace(a,pads=frozenset()))[0]['state']=='off_table_no_pad'
assert spans(replace(a,table=True,pads=frozenset()))[0]['state']=='table_no_pad'
assert spans(replace(a,pads=frozenset([next(iter(pads))])))[0]['state']=='one_pad_off_table'
for bad in [a,replace(b,time=-1),replace(b,run='other'),replace(b,subject='y'),
            replace(b,xyz=(0,0,float('nan'))),replace(b,pads=frozenset(['foreign']))]:
    try:
        spans(a,bad)
    except ValueError:
        continue
    raise AssertionError(bad)
assert policy_contact({'finger_contacts':{'left':True}})['pad_contact']=='unknown'
assert policy_contact({'finger_contacts':{'left':1,'right':True}})['pad_contact']=='unknown'
assert policy_contact({'finger_contacts':{'left':True,'right':True}})['same_object'] is None
cases=[]
for i in (1,2):
    root=Path(sys.argv[i])
    hashes={r.split('\t',2)[2]:r.split('\t')[0] for r in (out/f'E0{i}.tsv').read_text().splitlines()}
    def blob(name):
        data=(root/name).read_bytes()
        assert hashlib.sha256(data).hexdigest()==hashes[name]
        return data
    def read(name):
        return json.loads(blob(name))
    with np.load(io.BytesIO(blob('physics.npz')),allow_pickle=False) as ar:
        t=ar['time']
        addr=read('layout.json')['block0']
        xyz=ar['qpos'][:,addr:addr+3]
    pairs=read('contacts.json')
    assert len(t)==len(pairs)==len(xyz)
    end=read('events.json')['sim_s']
    samples=[]
    for k,ts in enumerate(t):
        if ts>end+1e-9:
            break
        contacts={v for pair in pairs[k] if 'block0' in pair for v in pair}
        samples.append(Sample(root.name,'block0',k,float(ts),'front_table' in contacts,
                              frozenset(contacts & pads),tuple(sorted(contacts-pads-{'block0','front_table'})),
                              tuple(map(float,xyz[k]))))
    rows=evidence(samples,pads)
    old=json.loads((out/'prior.json').read_bytes())[i-1]
    assert old['run']==root.name
    assert [(r['start'],r['end']) for r in rows]==[(r['first'],r['last']) for r in old['segments']]
    public=[]
    for key in sorted((k for k in hashes if k.endswith('.request.json') and k.split('.')[0].isdigit()),key=lambda k:int(k.split('.')[0])):
        for msg in read(key)['messages']:
            if msg['role']!='tool':
                continue
            try:
                v=json.loads(msg['content'])
            except (TypeError,ValueError):
                continue
            if not isinstance(v,dict) or not isinstance(v.get('body_measurement'),dict) or not v.get('attempt_id'):
                continue
            if any(z['attempt']==v['attempt_id'] for z in public):
                continue
            public.append(dict(attempt=v['attempt_id'],first_input=int(key.split('.')[0]),
                               **policy_contact(v['body_measurement'])))
    cases.append(dict(run=root.name,offline_only=rows,policy_fields_only=public))
    print(root.name,[(r['samples'],round(r['elapsed_s'],4),[round(v*1000,3) for v in r['delta_m']]) for r in rows if r['state']=='bilateral_off_table'],[(r['first_input'],r['pad_contact']) for r in public])
(out/'result.json').write_text(json.dumps(cases,indent=2))
