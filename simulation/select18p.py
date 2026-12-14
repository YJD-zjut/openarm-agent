"""Manual readability gate from the archived sheet, not an automated visual oracle."""
from pairs18p import *
idx=json.loads((D/'index.json').read_text())
src=rows(D/'data/pairs.jsonl')
# Package text directly visible at wrist. Preserve exact image sets, cross the two names.
names={'7687526d4ce1':'chocolate pudding','9968ee0de17a':'cream cheese'}
meta=[]
with (D/'data/readable.jsonl').open('w') as out:
 for i,(m,x) in enumerate(zip(idx,src,strict=True)):
  key=m['state'][:12]
  if key not in names or m['label']!='match':continue
  assert m['target']==names[key] and m['split']=='candidate'
  for t in names.values():
   d=json.loads(json.dumps(x))
   q=d['messages'][0]['content'][-1];q['text']=q['text'].replace('the '+names[key]+'?', 'the '+t+'?')
   assert 'the '+t+'?' in q['text']
   y='match' if t==names[key] else 'mismatch'
   d['messages'][-1]['content']=y
   meta.append(dict(m,source=i,target=t,label=y))
   print(json.dumps(d),file=out)
assert len(meta)==12 and len(set(m['layout'] for m in meta))==2
(D/'readable_index.json').write_text(json.dumps(meta,indent=1))
