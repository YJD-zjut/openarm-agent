"""Offline matched outcomes, prior to any interpretation."""
import json,hashlib
from pathlib import Path
r=Path('runs')
def load(p):return json.loads((r/p).read_text())
x=load('choices.json')
y=load('test.json')
t=range(3200,3216)
for i in t:
 def trace(s):
  a=load(str(i)+s+'.json')
  return (r/a['run']/'evaluation/trace.jsonl').read_bytes().splitlines()[:10]
 assert trace('L')==trace('R') and len(trace('L'))==10
for m,b in x.items():
 if m.endswith('1'):continue
 results=[''.join(str(int(y[str(i)+'LR'[j]]['lift']==[g])) for g,j in enumerate(row)) for i,row in zip(t,b)]
 print(m, 'blocks4',sum(l==v=='11' for l,v in zip(results[::2],results[1::2])),'left',sum(j==0 for row in b for j in row),'outcomes',' '.join(results))
