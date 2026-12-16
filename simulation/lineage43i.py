"""Read-only audit from hc/lab/simulation, using frozen desktop and Github extracts."""
import json,csv,hashlib,base64,re,collections
from pathlib import Path as P
s=P('../../..')
i=P('../../i43')
def lines(p):return list(map(json.loads,p.read_text().splitlines()))
def sha(b):return hashlib.sha256(b).hexdigest()
h={x['run']:x for x in lines(P('../../h43/release/matched.jsonl'))}
p=s/'v18p'
audit={x['run']:x for x in lines(p/'audit.jsonl') if x.get('item')}
d={}
for m,row in zip(json.loads((p/'readable_index.json').read_text()),lines(p/'data/readable.jsonl'),strict=True):
 if m['prior']!='none':continue
 k=m['run'];r=audit[k];t=h[k]
 imgs=[sha(base64.b64decode(c['image_url']['url'].split(',')[1])) for c in row['messages'][0]['content'] if 'image_url' in c]
 assert imgs==r['images'] and len(imgs)==4
 assert all(o==[r['item']] and z[r['item']]>0 for o,z in r['evidence'])
 assert row['messages'][-1]['content']==m['label']==('match' if m['target'].replace(' ','_')+'_1'==r['item'] else 'mismatch')
 d[k]=[r['state'],r['item'],t['trace'],t['term'],r['a'],r['b'],r['evidence'],imgs]
out=dict(desktop=d)
for mode in ['scope','local']:
 a=re.findall(r"^[01] \('([a-f0-9]+)', '[^']+', '(\w+)'\) (True|False) ([ABC]) ",(s/f'v19b/{mode}.log').read_text(),re.M)
 assert len(a)==16 and all(y==('C' if part=='True' and mode=='scope' else 'A' if l=='match' else 'B') and k in [v[0][:12] for v in d.values()] for k,l,part,y in a)
 out[mode]=a
n=[(x['state'],x['q'],x['ans']) for x in lines(s/'v19c/name.jsonl') if x['step']==0 and x['split']=='fit' and x['kind']=='default']
out['name']=[len(n),len(set(n))]
w=s/'d027/lab/simulation/runs'
f=json.loads((w/'fit.json').read_text())
out['D027']={str(j):[f[str(j)+k]['lift'] for k in 'LR'] for j in range(2502,2518)}
assert all(sorted(a)==[[0],[1]] for a in out['D027'].values())
manifest={b:a for a,b in (l.split(maxsplit=1) for l in (i/'SHA256SUMS').read_text().splitlines())}
for fn in ['labels.json','outcomes.jsonl']:assert sha((i/fn).read_bytes())==manifest['./'+fn]
labs=json.loads((i/'labels.json').read_text())
o={x['run']:x for x in lines(i/'outcomes.jsonl')}
sel=[]
for x in labs:
 if not x['eligible']:continue
 k=x['run'];a=o[k];key=x['key'];path='./a21/simulation/runs/'+k+'/'
 assert k not in h and a['trace_sha']==x['trace']==manifest[path+'evaluation/trace.jsonl']
 for field in ['request','response']:assert x[field]==manifest[path+str(x['turn'])+'.'+field+'.json']
 assert a['actions'][0]['eligible_lift'] and a['actions'][0]['held']==x['held']==[{'P':'chocolate_pudding_1','J':'orange_juice_1'}[key[0]]]
 sel.append(x)
log=re.findall(r'^(\d+) ([JP]\d+) ',(i/'train.log').read_text(),re.M)
assert log==[(str(j),sel[j%len(sel)]['key']) for j in range(16)]
ev=list(csv.DictReader((i/'paired.csv').open()))
group=lambda k:(int(k[1:])-40)//2
assert not {group(x['key']) for x in labs}&{group(x['key']) for x in ev}
out.update(selected=sel,log=log,eval_counts=[sum(x[c+'_strict']=='True' for x in ev) for c in 'BL'],collection=len(labs))
out['weights']={str(x):sha(x.read_bytes()) for z in [s/'v19a',s/'v19b',s/'v19c',w,i] for x in z.glob('**/adapter_model.safetensors')}
print(out['name'],out['eval_counts'],len(out['weights']),len(labs))
(i/'release/lineage.json').write_text(json.dumps(out,indent=2)+'\n')
