"""Exploratory frozen offline probe. One sample per first executed grasp.
No online selection, no branch labels or object states in features.
"""
import sys,math,json,statistics
from pathlib import Path
def read(p):return json.loads(p.read_text())
def features(a):
 x=a['first']
 if not x or x['before']!=10:return
 p=Path(x['action']['path'])
 req=read(p)
 # Reconstruct only what was returned to this decision, not hidden alternatives.
 for m in reversed(req['messages']):
  if m['role']!='tool':continue
  z=json.loads(m['content'])
  opt=next((v for v in z.get('preview',z).get('options',[]) if v['preview_id']==x['choice']),None)
  if opt:
   c=opt['contact_m'];cam=x['camera']
   return dict(key=a['key'],goal=a['key'][0],xy=x['xy'],cam=cam,rank=x['rank'],
     geo=[1000*opt['width_m'],1000*c[2]],held=x['effect']['held'],ok=x['effect']['eligible_lift'])
def evaluate(rows):
 out=[]
 for r in rows:
  # Test on an unseen region of proposed grasp xy. Always remove the paired scene.
  train=[t for t in rows if t['goal']==r['goal'] and t['family']!=r['family'] and math.dist(r['xy'],t['xy'])>.06]
  if not train:continue
  def vote(attr):
   if attr in ('rank','cam'):
    selected=[t for t in train if t[attr]==r[attr]] or train
   else:
    selected=sorted(train,key=lambda t:math.dist(t[attr],r[attr]))[:3]
   return 2*sum(t['ok'] for t in selected)>=len(selected)
  out.append(dict(key=r['key'],n=len(train),actual=r['ok'],keep=True,**{a:vote(a) for a in ('rank','cam','xy','geo')}))
 return out
def main():
 rows=[]
 for line in open(sys.argv[1]):
  pair=json.loads(line)
  if not pair['matched']:continue
  for a in pair['episodes']:
   r=features(a)
   if r:rows.append(dict(r,family=pair['keys'][0]))
 pred=evaluate(rows)
 print(json.dumps(dict(rows=rows,pred=pred,counts={m:dict(keep_good=sum(q[m] and q['actual'] for q in pred),reject_good=sum(not q[m] and q['actual'] for q in pred),flag_bad=sum(not q[m] and not q['actual'] for q in pred),miss_bad=sum(q[m] and not q['actual'] for q in pred)) for m in ('keep','rank','cam','xy','geo')})))
if __name__=='__main__':main()
