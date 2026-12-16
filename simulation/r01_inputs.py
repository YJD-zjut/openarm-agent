"""Desktop R01-01 inventory. No generation or environment step."""
import json,sys,hashlib,subprocess,importlib.metadata as md
from pathlib import Path as P
import numpy as np
out=P('../../R01/release')
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def rows(p):return list(map(json.loads,p.read_text().splitlines()))
def write(k,d):(out/k).write_text(json.dumps(d,sort_keys=True,indent=2)+'\n')
def digest(x):return sha(np.asarray(x,dtype='<f8').tobytes())
role=sys.argv[1]
write(role+'.json',dict(python=sys.version,deps=sorted(set(d.name+'=='+d.version for d in md.distributions() if d.name))))
if role=='bench':
 import torch
 src=next(P('../../v10/benchmark/lib').glob('python*/site-packages/libero/libero'))
 # reserve distinct raw LIBERO state identities, never render or run the two here
 pool={}
 for f in P('../../..').glob('*/lab/simulation/runs/cross14/*/states.npy'):
    pool.setdefault(digest(np.load(f)[0]),set()).add(f.parent.name)
 dev={}
 for k in ('3302','3502','1842','3501'):
    p=P('runs/cross14')/k
    m=read(p/'source.json')
    f=src/'init_files'/(m['task']+'.pruned_init')
    assert sha(f.read_bytes())==m['source']
    assert digest(np.load(p/'states.npy')[0])==digest(torch.load(f,weights_only=False)[m['index']])
    assert all(n+'_1' in (p/'task.bddl').read_text() for n in ['ketchup','bbq_sauce'])
    dev[k]=dict(m,raw=digest(np.load(p/'states.npy')[0]),files={x.name:sha(x.read_bytes()) for x in p.iterdir() if x.is_file()})
 assert len({d['raw'] for d in dev.values()})==4
 held=[]
 for name,idx in [('tomato_sauce',47),('salad_dressing',48)]:
    f=src/'init_files/libero_object'/('pick_up_the_'+name+'_and_place_it_in_the_basket.pruned_init')
    a=torch.load(f,weights_only=False)
    h=digest(a[idx]);assert h not in pool and h not in [d['raw'] for d in dev.values()] and all(z['raw']!=h for z in held)
    held.append(dict(file=f.name,index=idx,raw=h,source=sha(f.read_bytes()),historical_novelty='unknown beyond indexed desktop snapshots'))
 write('layouts.json',dict(development=dev,reserve=held,unique_indexed=len(pool),seed=101))
else:
 from harness01.context import count
 episodes=[]
 for z in rows(P('../../d41/paired.jsonl')):
    p=P('runs')/z['run'];stats=[]
    for j,c in enumerate(rows(p/'context.jsonl')):
        wire=(p/(c['wire']+'.wire')).read_bytes()
        assert sha(wire)==c['wire']
        w=json.loads(wire);a=read(p/f'{j}.native.json')
        u=a['usage'];assert (w['model'],w['temperature'],w['reasoning_effort'],w['max_tokens'])==('qwen4',0,'low',4096)
        n=count(w)
        stats.append(dict(wire=c['wire'],schema=sha(json.dumps(w['tools'],sort_keys=True).encode()),prompt=u['prompt_tokens'],now=n,completion=u['completion_tokens']))
    assert len(stats)==z['requests']
    episodes.append(dict(z,trace=sha((p/'evaluation/trace.jsonl').read_bytes()),calls=stats))
 write('wire.json',episodes)
