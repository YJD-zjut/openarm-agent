"""Same commands and same source physical states, different professional control."""
from r03f_evidence import events,root
import json,gzip,sys

def paired(a,b,n):
    def data(tag):
        d=root/tag
        events(tag)
        return ([r['cmd'] for r in map(json.loads,(d/'control/audit.jsonl').read_bytes().splitlines())],
                (d/'evaluation/trace.jsonl').read_bytes().splitlines(),
                list(map(json.loads,gzip.open(d/'evaluation/loads.jsonl.gz'))))
    u,t,_=data(a)
    v,w,_=data(b)
    assert u==v and t[:n]==w[:n] and min(len(t),len(w))>n
    for tag in [a,b]:
        r=data(tag)[2][25*n:]
        f=[x['solve_z_N'][1] for x in r]
        print(tag,len(r)//25,'peak table N',max(f),'impulse Ns',sum(f)*.002,'last',f[-1])
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    paired('FS27','FS11',92)
    paired('FS28','FS29',81)
