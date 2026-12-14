"""Assemble review-only decision records. Withhold oracle data from inputs."""
import hashlib,json
from pathlib import Path
R=Path('../../v18l')
def load(p):return json.loads(p.read_text())
def rows(n):return [json.loads(s) for s in (R/(n+'.jsonl')).read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
scored=rows('decisions_scored')
screen={r['key']:r for r in rows('screen')}
assert len(screen)==24 and len(scored)==9*(1+4+3)+12
index=[];oracle=[];refs={}
for a in rows('audit'):
 k=a['key'];s=screen[k];p=Path('runs')/a['run'];d=R/'decisions'/k
 assert sha(p/'evaluation/trace.jsonl')==s['trace_sha256']
 if k.endswith(tuple('L'+g for g in 'ABCDE')):
  ref=Path('runs')/s['reference']
  refs[k]=dict(negative_branch=a['run'],alternate=ref.name,alternate_trace_sha256=sha(ref/'evaluation/trace.jsonl'),scope='pre-placement only, controlled, not a recovery')
 if s['scope']!='outcome_review':continue
 for mode in '01':
  answers=[r for r in scored if r['key']==k and (r['arm'] in ['q'+mode,'g'+mode] or (mode=='0' and r['arm'] in ['K','repeat0','repeat1']))]
  payload=load(d/f'q{mode}.request.json')['messages']
  assert payload==load(d/f'g{mode}.request.json')['messages']
  assert len(payload)==1 and len(payload[0]['content'])==5
  ident=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
  index.append(dict(id=ident,input_file=str((d/f'q{mode}.request.json').relative_to(R)),field='messages',split_group=a['layout'],split='development',train=False))
  floor=any('floor' in str(z) for z in next(x for x in rows('contact') if x['key']==k)['contact'])
  positive=any(x['correct'] for x in answers)
  negative=any(not x['correct'] and x['decision'] in ['confirm','recover'] for x in answers)
  oracle.append(dict(id=ident,key=k,trace=s['trace_sha256'],outcome=a['official'],floor_contact=floor,
    review='opposed' if positive and negative else 'other',scope='outcome only; action not validated',responses={x['arm']:x['decision'] for x in answers},train=False))
assert len(set(x['id'] for x in index))==len(index)==18
for name,data in [('input_index',index),('review_only',oracle),('branch_refs',[dict(key=k,**v) for k,v in refs.items()])]:
 (R/(name+'.jsonl')).write_text(''.join(json.dumps(v)+'\n' for v in data))
print('opposed',[(x['key'],x['responses']) for x in oracle if x['review']=='opposed'])
