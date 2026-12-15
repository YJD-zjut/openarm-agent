"""Freeze all choices before obtaining physical test results. Input: far RGB + verified training effects."""
from d025 import *
import cv2,numpy as np,itertools,collections
from reuse14 import pair
def read(p):return json.loads(p.read_text())
def eff(out,i,j):return out[str(i)+'LR'[j]]['lift']
def features(i,kind):
 f=fixture(i)
 if kind=='hsv':return np.array(pair(f))
 a=cv2.imread(str(f/'far.png'))
 if kind=='gray':a=cv2.cvtColor(a,cv2.COLOR_BGR2GRAY)
 x=np.array([cv2.resize(a[165:220,c-22:c+22],(8,8),interpolation=cv2.INTER_AREA).flatten() for c in (144,240)],float)
 return x/np.linalg.norm(x,axis=1,keepdims=True)
def predict():
 fit=read(R/'fit.json')
 valid={i:eff(fit,i,0)[0] for i in cases('fit') if sorted([eff(fit,i,j) for j in (0,1)])==[[0],[1]]}
 assert 2500 in valid
 pool=sorted(i for i in valid if i>=2502)
 out={}
 for kind in ('rgb','gray','hsv'):
  x={i:features(i,kind) for i in range(2500,2534)}
  def model(ids):
   bank=np.array([x[i][[valid[i],1-valid[i]]] for i in [2500]+ids])
   def choose(i):
    s=(bank@x[i].T).max(axis=0)
    return int(s[1,0]+s[0,1]>s[0,0]+s[1,1])
   return choose
  old=model([])
  val={i:int(old(i)!=valid[i]) for i in pool}
  rows=[]
  for ids in [[],*[[i] for i in pool],*[[i,j] for i,j in itertools.combinations(pool,2) if i//2!=j//2],pool]:
   t=time.perf_counter()
   h=model(ids)
   preds=[h(i) for i in cases('test')]
   rows.append(dict(ids=ids,repair=sum(val[i] for i in ids),pred=preds,ms=1000*(time.perf_counter()-t)))
  out[kind]=rows
 with (R/'pred.json').open('x') as f:json.dump(out,f)
def score():
 y=read(R/'test.json')
 for part in ['fit','test']:
  a=read(R/(part+'.json'))
  assert len(a)==2*len(cases(part))
  ph=[read(R/(k+'.json')) for k in a]
  print(part,collections.Counter(p['result'] for p in ph),sum(p['end']['steps'] for p in ph),round(sum(p['wall'] for p in ph),3),sum(bool(v['lift']) for v in a.values()))
 for kind,rows in read(R/'pred.json').items():
  def outcomes(r):
   return np.array([eff(y,i,b^t)==[t] for i,b in zip(cases('test'),r['pred'],strict=True) for t in (0,1)])
  orig=outcomes(rows[0])
  print(kind,'base',orig.sum(),'all',outcomes(rows[-1]).sum(),'left',sum(bool(eff(y,i,0)) for i in cases('test')))
  for r in rows:
   v=outcomes(r)
   r.update(gain=int((v&~orig).sum()),loss=int((orig&~v).sum()),net=int(v.sum()-orig.sum()),changed=[i for i,b,c in zip(cases('test'),r['pred'],rows[0]['pred']) if b!=c])
  for n in (1,2):
   for g in [None,*range(n+1)]:
    sub=[r for r in rows[1:-1] if len(r['ids'])==n and (g is None or r['repair']==g)]
    if sub: print(n,g,len(sub),*[round(np.mean([r[k] for r in sub]),3) for k in ('gain','loss','net')],collections.Counter(r['net'] for r in sub))
  print('all',rows[-1]['gain'],rows[-1]['loss'],'ms median',round(np.median([r['ms'] for r in rows]),4))
  print('singles',[(r['ids'][0],r['repair'],r['net']) for r in rows if len(r['ids'])==1])
  (R/(kind+'.json')).write_text(json.dumps(rows))
if __name__=='__main__':dict(predict=predict,analyze=score)[sys.argv[1]]()
