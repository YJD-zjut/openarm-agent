"""Descriptive, after unblinding. Does not replace the frozen 15mm/15deg score."""
from pathlib import Path
import json
for dist in [10,15,20,25]:
 for angle in [10,15,20]:
  groups={}
  for i in range(3101,3107):
   for row in map(json.loads,Path(f'../../{i}.jsonl').read_text().splitlines()):
    _,mu,m,k=row['key'].split('_')
    ok=(row['status']=='done' and abs(row['dx']-100)<=dist and abs(row['dy'])<=15 and row['rot']<=angle and row['other']<=10 and row['spread']<=3)
    if dist==angle==15:assert ok==row['ok']
    groups.setdefault((i,mu),{})[m+k]=int(ok)
  arms=sorted(next(iter(groups.values())))
  fixed=[sum(g[a] for g in groups.values()) for a in arms]
  known=sum(max(sum(g[a] for (i,m),g in groups.items() if m==mu) for a in arms) for mu in ['0.12','0.8'])
  layout=sum(max(sum(g[a] for (j,m),g in groups.items() if j==i) for a in arms) for i in range(3101,3107))
  print(dist,angle,arms,fixed,'known',known,'layout oracle',layout,'joint oracle',sum(max(g.values()) for g in groups.values()))
