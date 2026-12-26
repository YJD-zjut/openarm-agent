"""Replay archived guard records, without MuJoCo stepping or reauthorizing contacts."""
import json,sys
from pathlib import Path
from dataclasses import asdict
from rua_r06.reconcile import check,lines
from r01_bound import Bound


def replay(root):
    row=lines(root/'control/audit.jsonl')[-1]
    receipt=row['receipt'];key=(receipt['execution'],row['revision'])
    check(receipt['status']=='unknown' and row['action']=='move','scope')
    source=lines(root/'evaluation/a11.jsonl')
    source=[r for r in source if r['key'][0]==key[0]]
    check(len(source)==len(row['samples']),'evaluation coverage')
    contacts={tuple(k):c for k,c in row['events']}
    faults={tuple(k):v for k,v in row['errors']}
    nodes={n for _,pairs in row['events'] for n,_ in pairs}
    check(nodes=={16},'specific recorded finger topology')
    b=Bound(*key,row['width'],row['action'],{16:'finger'},
            [('finger','local',a) for a in ('close','carry','release')],[])
    for i,(sample,raw) in enumerate(zip(row['samples'],source)):
        index=tuple(sample[:2]);terminal=i==len(row['samples'])-1
        check(index==tuple(raw['index']) and terminal==raw['terminal'],'sample identity')
        check(sample[2]==raw['time'] and sample[3]==raw['fingers'],'raw contact identity')
        if index in faults:b.flag(index,faults[index])
        if terminal:
            result=b.seal(key,receipt['steps'],True,(index,contacts.get(index,[])))
        else:b.scan(key,index,contacts.get(index,[]))
    check(json.loads(json.dumps(asdict(result)))==receipt,'receipt reconstruction')
    check(b.audit()['errors']==[(tuple(k),v) for k,v in row['errors']],'fault reconstruction')
    first=next(r for r in source if r['fingers'])
    return dict(run=root.name,reconstructed_receipt=receipt,
        first_physical_sample=dict(index=first['index'],time=first['time'],error=first['error'],fingers=first['fingers']),
        later_faults=row['errors'],samples=len(source),
        explanation='Geometry test maps out-of-scope finger contact to null local permission, not unknown physical body. Later inward contact during move has no tracked close binding and adds unexpected-contact faults. Existing Bound seals unknown when faults exist. Client rejection is consistent with strict acknowledgment contract.',
        scope='Recorded S006 topology only. No verdict on safe contact, general geometry correctness, model blame or restoration permission.')


if __name__=='__main__':print(json.dumps(replay(Path(sys.argv[1])),indent=2))
