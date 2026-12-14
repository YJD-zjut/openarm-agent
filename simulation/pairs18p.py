"""Prepare blocked diagnostic and candidate labels. No evaluation fields in inputs."""
from pathlib import Path
from collections import Counter,defaultdict
import json,base64,hashlib,random,sys
D=Path('../../v18p');R=Path('runs')
def rows(f):return [json.loads(s) for s in f.read_text().splitlines()]
def pairs():
 raw=rows(D/'audit.jsonl');g=defaultdict(dict);seen=set()
 for x in raw:
  if x['reason']!='verified' or x['state'] in seen:continue
  seen.add(x['state'])
  g[x['layout']].setdefault(x['item'],x)
 print(len(raw),Counter(x['reason'] for x in raw),len(seen),len(g),sum(map(len,g.values())))
 for layout,items in sorted(g.items()):
  if len(items)<2:continue
  keys=sorted(items)
  for i,k in enumerate(keys):
   x=items[k];split='diagnostic' if x['fixture'] in (1822,1833) else 'candidate'
   pics=[]
   for f,h in zip(x['files'],x['images']):
    buf=(R/x['run']/f).read_bytes()
    assert hashlib.sha256(buf).hexdigest()==h
    pics.append(dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(buf).decode())))
   for name,label in ((k,'match'),(keys[(i+1)%len(keys)],'mismatch')):
    target=name.removesuffix('_1').replace('_',' ')
    for prior in ('none','match','mismatch'):
     text='Before then after grasp, each global then wrist. Is the lifted item the '+target+'? '
     if prior!='none':text+='A fallible initial hypothesis is '+prior+'. '
     text+='Use visible evidence. Reply only match, mismatch or uncertain.'
     q=[dict(role='user',content=pics+[dict(type='text',text=text)])]
     yield dict(split=split,layout=layout,state=x['state'],run=x['run'],target=target,label=label,prior=prior),dict(messages=q+[dict(role='assistant',content=label)])
if __name__=='__main__':
 out=D/'data';out.mkdir(exist_ok=True)
 idx=[]
 with (out/'pairs.jsonl').open('w') as f:
  for meta,d in pairs():
   idx.append(meta);print(json.dumps(d),file=f)
 print(Counter(m['split'] for m in idx))
 assert not any(Counter(m['label'] for m in idx if (m['split'],m['target'],m['prior'])==k)['match']!=Counter(m['label'] for m in idx if (m['split'],m['target'],m['prior'])==k)['mismatch'] for k in set((m['split'],m['target'],m['prior']) for m in idx))
 (D/'index.json').write_text(json.dumps(idx,indent=1))
 if 'infer' in sys.argv:
  from review18n import ask
  root=D/('low' if 'low' in sys.argv else 'probe');root.mkdir(exist_ok=True)
  jobs=[(i,x) for i,x in enumerate(rows(out/'pairs.jsonl')) if idx[i]['split']=='diagnostic']
  random.Random(1816).shuffle(jobs)
  for i,x in jobs:
   if (root/f'{i}.received.json').exists():continue
   ask(dict(model='qwen4',messages=x['messages'][:-1],temperature=0,max_tokens=512,reasoning_effort='low' if 'low' in sys.argv else 'none'),root/str(i),False)
   print(i,flush=True)
