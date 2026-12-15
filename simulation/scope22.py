"""Post-hoc transfer probe: only past verified positives, no test labels for calibration."""
import math,json,sys
from pathlib import Path
src=Path(sys.argv[1])
bank={'J':[],'P':[]}
for a in map(json.loads,(src/'release/scores.jsonl').read_text().splitlines()):
 for mode in ('low','none'):
  row=a[mode];x=row['first']
  if not x['effect']['eligible_lift']:continue
  req=json.loads((src/x['action']['path']).read_text())
  z=[json.loads(m['content']) for m in req['messages'] if m['role']=='tool']
  val=next(o for c in z for o in c.get('preview',c).get('options',[]) if o['preview_id']==x['choice'])
  bank[a['key'][0]].append((a['key'],mode,[val['width_m']*1000,val['contact_m'][2]*1000]))
cut={g:max(min(math.dist(x,y) for l,_,y in b if l!=k) for k,_,x in b) for g,b in bank.items()}
results=[]
for row in json.loads(Path(sys.argv[2]).read_text())['rows']:
 g=row['goal']
 d=min(math.dist(row['geo'],y) for _,_,y in bank[g])
 results.append(dict(key=row['key'],mm=d,flag=d>cut[g],lift=row['ok']))
print(json.dumps(dict(reference=bank,threshold_mm=cut,results=results)))
