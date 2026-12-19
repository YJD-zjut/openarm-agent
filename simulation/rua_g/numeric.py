"""FS archive audit. Compare binary64 dot products against exact binary fractions.
No tolerance on raw data, role, clocks, signs or specified decision boundaries.
Run from Scientist simulation directory with PYTHONPATH including that directory.
"""
import gzip
import hashlib
import json
import math
from fractions import Fraction as F
from pathlib import Path
from rua_f.loads import channels
from r03f_alignment import pair

if not __debug__:
    raise RuntimeError('need assertions')


def equivalent(row, measured, boundaries=(0,)):
    stored = row['solve_z_N']
    if list(measured[:3]) != stored[:3]:
        return False
    a,b = float(measured[3]), stored[3]
    if not all(math.isfinite(x) for x in (*stored,a)):
        return False
    if any((a>k)-(a<k) != (b>k)-(b<k) for k in boundaries):
        return False
    terms = [F(x)*F(y) for c in row['contacts'] if c['role']=='hand' and c['force_N'] is not None
             for x,y in zip(c['force_N'],c['on_target_normal'],strict=True)]
    # Classical forward bound for summing n floating products. n also bounds
    # the number of roundings per term through 3-vector dots + hand sums.
    if not terms:
        return a==b==0
    n=len(terms)
    exact=sum(terms)
    bound=F(n,2**53-n)*sum(map(abs,terms))
    return max(abs(F(x)-exact) for x in (a,b))<=bound


def audit(tag):
    root=Path('r03c_data')/tag
    files=json.loads((root/'files.json').read_bytes())
    def read(name,key):
        raw=(root/name).read_bytes()
        data=gzip.decompress(raw)
        assert hashlib.sha256(raw if key.endswith('.gz') else data).hexdigest()==files[key]
        return map(json.loads,data.splitlines())
    events=read('a11.jsonl.gz','evaluation/a11.jsonl')
    data=read('evaluation/loads.jsonl.gz','evaluation/loads.jsonl.gz')
    count=changes=release=0
    for e,b in zip((a for a in events if not a['terminal']),data,strict=True):
        assert e['time']==b['solve_s']
        if e['action']=='release':
            pair(e,b)
            release+=1
        v=channels(b,[0,0,1])
        assert equivalent(b,v)
        if v[3]!=b['solve_z_N'][3]:
            changes+=1
            assert not equivalent(b,v,(b['solve_z_N'][3],))
            assert not equivalent(b,[*v[:3],-v[3]])
        count+=1
    print(tag,'rows',count,'fourth differs',changes,'release pair checks',release)


if __name__=='__main__':
    for tag in ('FS10','FS32','FS37','FS47','FS55'):
        audit(tag)
