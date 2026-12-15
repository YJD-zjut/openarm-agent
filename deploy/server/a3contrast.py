import json,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'simulation'))
from index20a2 import audit,read,R
out=[]
for row in read(Path('../labels.json')):
    k=row['key']
    arms=[]
    for f in sorted(Path('.').glob('X?'+k+'.audit')):
        b=audit(f)
        m=read(R/(b['mode']+'18f')/k/'fork.json')
        assert m['parent']==row['run'] and len(b['actions'])==1
        arms.append(dict(rank=m['rank'],replay=m['choice']==m['original'],effect=b['actions'][0],trace=b['trace_sha']))
    if arms:assert sum(a['replay'] for a in arms)==1
    out.append(dict(key=k,source='fixed-not-self',arms=arms))
print(json.dumps(out,indent=2))
