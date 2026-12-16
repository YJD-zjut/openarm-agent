"""Compare v2 artifacts against db0311f and test dropout proxies without motion."""
from pathlib import Path
import json,itertools
from r01_reconcile import load, verify
from hashlib import sha256

root=Path('../../R01')
def folder(p):
    return Path('runs')/json.loads(p.read_text())['run']

for p in sorted((root/'audit2').glob('*.json')):
    f=folder(p)
    old=folder(root/'bound/release'/('probe2.json' if p.stem=='3302-0' else p.name))
    h,w,t=load(f)
    verify(h,w,t)
    baseline=load(old)[2]
    # Exclude terminal samples at duplicate physical times and release.
    seq=[bool(c) for r in w if r['action'] in ('close','carry') for _,_,_,c in r['samples'][:-1]]
    gaps=[]
    if any(seq):
        seq=seq[seq.index(True):len(seq)-seq[::-1].index(True)]
        gaps=[len(list(g)) for v,g in itertools.groupby(seq) if not v]
    print(p.stem,len(t),sum(len(r['samples'])-1 for r in w),len(w),t==baseline,
          'gaps',len(gaps),max(gaps,default=0),'terminal',w[-1]['receipt']['status'])
    for r in w:
        if r['action'] in ('carry','close','release'):
            run=[(bool(k),len(list(g))) for k,g in itertools.groupby(r['samples'][:-1],key=lambda x:bool(x[-1]))]
            print(' ',r['action'],run[:8])
