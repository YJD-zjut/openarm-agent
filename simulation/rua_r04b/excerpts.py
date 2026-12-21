"""Lossless raw solve subsets, not synthetic reconstruction of old engine flags."""
from pathlib import Path
import os,gzip,hashlib,json
from collections import deque
from math import fsum
out=Path(os.environ['R04_OUTPUT'])
for tag,index in [('RB59','RB61'),('RB65','RB68')]+[('RB73'+s,'RB74') for s in 'ABCD']:
    root=Path('runs')/(out.parent/f'R04M-{tag}/log').read_text().split()[1]
    raw=root/'solve.jsonl.gz'
    digest=hashlib.sha256(raw.read_bytes()).hexdigest()
    assert any(s.split('\t')==[digest,str(raw.stat().st_size),str(raw)] for s in (out.parent/f'R04M-{index}/index.tsv').read_text().splitlines())
    target='block1' if index=='RB74' else 'block0'
    tail=deque(maxlen=100)
    extreme={}
    count=0
    for line,b in enumerate(gzip.open(raw),1):
        r=json.loads(b)
        if r['target']!=target:continue
        assert r['run']==root.name
        count+=1
        tail.append((line,b))
        hand=[c for c in r['contacts'] if c['role']=='hand']
        table=[c for c in r['contacts'] if c['role']=='table']
        force=fsum(fsum(x*y for x,y in zip(c['force_N'],c['on_target_normal'])) for c in hand)
        for name,val in [('hand_normal_N',force),('table_depth_m',max((-c['gap_m'] for c in table),default=0))]:
            if name not in extreme or val>extreme[name][0]:extreme[name]=(val,line,b)
    chosen=dict(tail)
    for _,n,b in extreme.values():chosen[n]=b
    with open(out/(tag+'.jsonl'),'xb') as f:
        for n in sorted(chosen):f.write(chosen[n])
    print(tag,root.name,digest,count,'extrema(value,line)',{k:v[:2] for k,v in extreme.items()},'original lines',sorted(chosen))
