"""Exploratory discovery fixed before fresh replications. No oracle at inference."""
from learn025 import *
def keys():return range(2600,2616)
def generate2():
 from capture14 import scene
 for i in keys():scene(fixture(i),2752+(i-2600)//2,i%2,offset=22)
def predict2():
 fit=read(R/'fit.json')
 from hashlib import sha256
 rows={}
 for kind in ('rgb','hsv'):
  for init in (2501,2517):
   for extra in ([],[2504]):
    ids=[init]+extra
    bank=[]
    for i in ids:
     assert sorted(eff(fit,i,j) for j in (0,1))==[[0],[1]]
     k=eff(fit,i,0)[0]
     bank.append(features(i,kind)[[k,1-k]])
    def choose(i):
     s=(np.array(bank)@features(i,kind).T).max(axis=0)
     return int(s[1,0]+s[0,1]>s[0,0]+s[1,1])
    rows[kind+str(init)+'+'+str(len(extra))]=[choose(i) for i in keys()]
    if kind=='rgb':assert choose(2504)==(eff(fit,2504,0)[0] if extra else 1-eff(fit,2504,0)[0])
 with (R/'locked.json').open('x') as f:json.dump(rows,f)
def score2():
 import d025
 d025.cases=lambda part:keys()
 d025.score('fresh')
def analyze2():
 a=read(R/'fresh.json')
 rows=read(R/'locked.json')
 ph=[read(R/(k+'.json')) for k in a]
 print('fresh',collections.Counter(p['result'] for p in ph),sum(p['end']['steps'] for p in ph),round(sum(p['wall'] for p in ph),3))
 for i in keys():
  t=[(R/a[str(i)+s]['run']/'evaluation/trace.jsonl').read_text().splitlines() for s in 'LR']
  assert t[0][:10]==t[1][:10]
 for k,v in rows.items():
  if not k.endswith('+0'):continue
  def ev(p):return np.array([[eff(a,i,b^j)==[j] for j in (0,1)] for i,b in zip(keys(),p,strict=True)])
  x,y=ev(v),ev(rows[k[:-1]+'1'])
  print(k,x.sum(),y.sum(),'gain',(~x&y).sum(),'loss',(x&~y).sum(),'block delta',(y.astype(int)-x).reshape(8,4).sum(1))
if __name__=='__main__':dict(gen=generate2,pred=predict2,score=score2,ev=analyze2)[sys.argv[1]]()
