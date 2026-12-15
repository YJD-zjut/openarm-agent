"""Post hoc decomposition of answer-token format and conditional binary loss."""
from pathlib import Path
import json,math
r=Path('runs')
y=json.loads((r/'fit.json').read_text())
for m in ('base','paired','cross','swap'):
 rows=list(map(json.loads,(r/(m+'.jsonl')).read_text().splitlines()))
 for name,rs in [('fit',rows[:32]),('new',[v for v in rows[32:] if v['g']<2 and not v['rev']])]:
  assert len(rs)==32
  print(m,name,'firstAB',sum(v['raw'] in (32,33) for v in rs),'choiceR',sum(v['choice'] for v in rs))
  if name=='fit':
   loss=0;correct=0
   for v in rs:
    a=int(y[str(v['i'])+'L']['lift']!=[v['g']])
    correct+=a==v['choice']
    loss+=math.log1p(math.exp(v['logits'][1-a]-v['logits'][a]))
   print('fitCorrect',correct,'binaryNLL',round(loss/32,5))
