"""Materialize exact old tool proposals, separately from scoring data."""
from pathlib import Path
import json,shutil,hashlib
def read(p):return json.loads(p.read_text())
for root,m,k in [('../../../g18/simulation','N1MC','P5'),('../../../g18/simulation','QA','P7'),('../../../ha/lab/simulation','H0','K'),('.','CR','K3'),('.','CA','J7')]:
 r=Path(root)/'runs'
 d=r/read(r/(m+'18f')/k/'run.json')['run']
 f=read(d/'config.json')['fixture14']
 src=r/'cross14'/str(f)
 dest=Path('runs/cross14')/str(f)
 if not dest.exists():shutil.copytree(src,dest)
 for name in ('task.bddl','states.npy','cameras.json'):assert (dest/name).read_bytes()==(src/name).read_bytes()
 slots=Path('../../d39/source')/k
 slots.mkdir(parents=True,exist_ok=True)
 rows=[];ids={}
 for c in read(d/'events.json')['calls']:
    out=read(d/f"{c['i']}.response.json")
    calls=out['choices'][0]['message']['tool_calls']
    func=next(x['function'] for x in calls if x['id']==c['id'])
    n=func['name'];a=json.loads(func['arguments'])
    assert n==c['tool']
    for key in ('preview_id','snapshot_id','target_id','object_id'):
        if key in a:a[key]=ids[a[key]]
    rows.append([n,a])
    z=c['result']
    if 'id' in z:ids[z['id']]=[len(rows)-1,'id']
    if 'snapshot_id' in z:ids[z['snapshot_id']]=[len(rows)-1,'snapshot_id']
    if 'fresh_snapshot' in z:ids[z['fresh_snapshot']['snapshot_id']]=[len(rows)-1,'fresh_snapshot','snapshot_id']
    for j,x in enumerate(z.get('options',[])):ids[x['preview_id']]=[len(rows)-1,'options',j,'preview_id']
    for j,x in enumerate(z.get('preview',{}).get('options',[])):ids[x['preview_id']]=[len(rows)-1,'preview','options',j,'preview_id']
    if n=='place_on_support':break
 assert rows[-1][0]=='place_on_support'
 (slots/'tools.json').write_text(json.dumps(rows))
 (slots/'source.json').write_text(json.dumps(dict(run=d.name,mode=m,fixture=f)))
 for name in ['events.json','route.jsonl','evaluation/trace.jsonl']:
    shutil.copyfile(d/name,slots/Path(name).name)
 print(k,len(rows))
