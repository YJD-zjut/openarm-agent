"""Reconcile substeps and copied end states without running physics."""
import gzip,json,hashlib
from pathlib import Path

def check(folder):
    files=json.loads((folder/'files.json').read_text())
    def load(name):
        b=gzip.decompress((folder/(name+'.jsonl.gz')).read_bytes())
        assert hashlib.sha256(b).hexdigest()==files['evaluation/'+name+'.jsonl']
        return list(map(json.loads,b.splitlines()))
    a=load('a11')
    pairs=load('pairs')
    n=0
    ends=[]
    for x,p in zip(a,pairs,strict=True):
        assert p[:3]==[x['key'],x['index'],x['terminal']]
        assert p[3]==x['time'] and abs(p[3]-n*.002)<1e-8
        if p[2]:
            ends.append([p[0][0],n,p[3]])
        else:n+=1
    assert n==len((folder/'evaluation/trace.jsonl').read_bytes().splitlines())*25 and ends and ends[-1][1]==n
    return dict(substeps=n,boundaries=ends)
if __name__=='__main__':
    print(json.dumps(check(Path('r03c_data/D01')),indent=2))
