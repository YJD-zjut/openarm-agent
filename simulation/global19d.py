"""Post hoc gated on changed advice, use only precomputed visual model decisions."""
from fork19d import *
for r in map(json.loads,(B/'views.jsonl').read_text().splitlines()):
 if r['noun']!='product' or r['view']!='global':continue
 k=r['k'];answer=r['answer']
 if answer in ('other','insufficient visual evidence'):continue
 goal='chocolate pudding' if k[0]=='P' else 'orange juice'
 a='match' if answer==goal else 'mismatch'
 if any(s['k']==k and s['mode'] in ('DD','DN','DT') and not s['blank'] and s['advice']==a for s in map(json.loads,(B/'reviews.jsonl').read_text().splitlines())):continue
 resume(k,'DG',a)
