"""Offline only. Held-out layouts remain quarantined."""
from study18k import cells,base,rule,read,json
import hashlib,collections
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
audit={d['cell']:d for d in map(json.loads,open(base/'audit.jsonl'))}
rows=[]
for k,g,f in cells():
    name=f'{k}_{g}_{f}';d=audit[name];p=base/'decisions'/name
    z=read(p/'features.json');ok=d['official'];assert d['constant'] and d['steps']<=230
    ref=None
    for mode in range(5):
        if mode==4:
            ans=rule(z['r']);tok=0;sec=z['seconds'];req=None
        else:
            req=p/f'{mode}.request.json';v=read(req);im=v['messages'][0]['content'][:-1]
            if ref is None:ref=im
            assert ref==im
            r=read(p/f'{mode}.response.json');a=r['response']
            ans=(a['choices'][0]['message'].get('content') or '').strip()
            tok=a['usage']['total_tokens'];sec=r['seconds']
        valid=ans in ['confirm','recover','recheck']
        tag='invalid' if not valid else 'abstain' if ans=='recheck' else 'correct' if (ans=='confirm')==ok else 'false_success' if not ok else 'false_failure'
        rows.append(dict(mode=mode,layout=k,cell=name,mm=d['mm'],moved=d['mm']>30,success=ok,decision=ans,tag=tag,tokens=tok,seconds=sec,request_sha256=sha(req) if req else None,source_sha256=sha(base/name/'audit.json'),training=False))
    print(name,d['mm'],ok,z['t'].get('xy_mm'),z['r'].get('orange_patch_minus_current_basket_center_xy_mm'),[x['decision'] for x in rows[-5:]])
for sub in ('all','validation'):
 for i in range(5):
    x=[r for r in rows if r['mode']==i and (sub=='all' or r['layout']!='J')]
    print(sub,i,dict(collections.Counter(r['tag'] for r in x)),sum(r['tokens'] for r in x),round(sum(r['seconds'] for r in x),2))
    print('paired',sum(all(r['tag']=='correct' for r in x if (r['layout'],r['moved'])==key) for key in set((r['layout'],r['moved']) for r in x)))
with open(base/'labels.jsonl','w') as out:
 for r in rows:print(json.dumps(r),file=out)
