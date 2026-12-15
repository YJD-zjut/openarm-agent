"""Offline consistency assertions. Does not enter the model or the simulation."""
import hashlib, json,sys
from pathlib import Path
import numpy as np

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
def digest(a):
    a=np.ascontiguousarray(a)
    return hashlib.sha256(str((a.dtype,a.shape)).encode()+a.tobytes()).hexdigest()

def check(mode,key):
    root=Path('runs')
    p=root/read(root/(mode+'18f')/key/'run.json')['run']
    e=read(p/'events.json')
    out=dict(mode=mode,key=key,run=p.name,termination=e['termination'],wall=e['wall_s'],
             steps=len((p/'evaluation/trace.jsonl').read_text().splitlines()))
    if mode!='HR':
        out.update(requests=len(e['requests']),tokens=sum((x['usage'] or {}).get('total_tokens',0) for x in e['requests']),
                   model_s=sum(x['s'] for x in e['requests']))
    if mode!='H0':
        entries=list(map(json.loads,(p/(p.name+'.jsonl')).read_text().splitlines()))
        records={r['id']:r for r in entries}
        assert len(records)==len(entries)
        def items(kind):return [r for r in entries if r['kind']==kind]
        for j,r in enumerate(entries,1):assert r['id']==f'{p.name}/{j}'
        for r in items('observation'):
            for camera,info in r['cameras'].items():
                assert sha(p/(r['snapshot']+camera+'.png'))==info['display']
        for r in items('regions'):
            assert records[r['observation']]['snapshot']==r['source']['snapshot_id']
            for a in r['candidates']:
                assert digest(np.load(p/(a['local']+'.mask.npy')))==a['mask']
        for r in items('binding'):
            assert read(p/(r['object_id']+'.json'))['source']['snapshot_id']==records[r['observation']]['snapshot']
        for r in items('proposal'):
            assert sha(p/f"{r['turn']}.request.json")==r['request']
        paired={r['proposal']:r for r in items('receipt')}
        for r in items('experience'):
            x=records[r['execution']]
            d=records[r['decision']]
            assert x['decision']==d['id'] and x['observation']==d['observation']==r['observation']
            link=d['intent']['proposal']
            if link in paired:result=paired[link]['result']
            else:
                failure,=[j for j in items('failure') if j['proposal']==link]
                assert r['status'] in ('unknown','not_started')
                result=dict(status=r['status'],operation_number=r['operation'],reason=failure['error'])
            assert hashlib.sha256(json.dumps(result,sort_keys=True,allow_nan=False).encode()).hexdigest()==r['receipt_hash']
        assert len(items('experience'))==len(items('execution'))
        out.update(observations=len(items('observation')),proposals=len(items('proposal')),
                   regions=len(items('regions')),bindings=len(items('binding')),linked=len(items('experience')))
    print(json.dumps(out))

for arg in sys.argv[1:]:check(*arg.split('/'))
