"""Recount observed data; leave inaccessible files and wall estimates out of the assertion."""
from pathlib import Path
import hashlib,json,sys
from collections import Counter
from rua_r04a.panda_files import archive
src=Path(sys.argv[1])
reported=json.loads((src/'r04b_checks/totals.json').read_bytes())
expected=sorted([*range(201,205),*range(211,219),221,230,*range(231,237),*range(241,249),251,252,*range(261,265)])
assert [r['tag'] for r in reported['records']]==['R04S'+str(t) for t in expected]
total=Counter(); ids=set()
for r in reported['records']:
    assert r['run'] not in ids
    ids.add(r['run'])
    p=src/'minimal/r03c_data'/r['tag']
    files,n,wire,_=archive(p)
    assert hashlib.sha256((p/'files.json').read_bytes()).hexdigest()==r['sha256_manifest']
    b=(p/'evaluation/trace.jsonl').read_bytes()
    assert hashlib.sha256(b).hexdigest()==files['evaluation/trace.jsonl']
    steps=[json.loads(l)['step'] for l in b.splitlines()]
    assert steps==list(range(1,len(steps)+1))
    counts=Counter(steps=len(steps),files=len(files),wires=n,requests=0,tokens=0,missing_usage=0)
    for i in range(1,n+1):
        wire(i)
        response=json.loads((p/f'{i}.response').read_bytes())
        if not response.get('usage'):
            print('no usage',r['tag'],i,bool(response.get('error')))
            counts['missing_usage']+=1
        elif not response.get('error'):
            counts.update(requests=1,tokens=response['usage']['total_tokens'])
    assert all(v==r.get(k,0) for k,v in counts.items()),(r['tag'],counts)
    total.update(counts)
    print(r['tag'],*counts.values())
assert all(v==reported['physical_runs'][k] for k,v in total.items())
print(len(ids),dict(total))
