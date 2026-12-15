"""Secondary sensitivity: rotate the starting experience within fit. Same physical table."""
from learn025 import *
def main():
 fit=read(R/'fit.json')
 valid={i:eff(fit,i,0)[0] for i in cases('fit') if sorted([eff(fit,i,j) for j in (0,1)])==[[0],[1]]}
 for kind in ('rgb','gray','hsv'):
  x={i:features(i,kind) for i in range(2500,2534)}
  t=read(R/'test.json')
  def model(ids):
   bank=np.array([x[i][[valid[i],1-valid[i]]] for i in ids])
   def choose(i):
    s=(bank@x[i].T).max(axis=0)
    return int(s[1,0]+s[0,1]>s[0,0]+s[1,1])
   return choose
  def score(h,omit=-1):
   return sum(eff(t,i,h(i)^j)==[j] for i in cases('test') if i//2!=omit for j in (0,1))
  rows=[]
  for init in valid:
   base=model([init])
   for i in valid:
    if i//2==init//2:continue
    h=model([init,i])
    rows.append([init,i,int(base(i)!=valid[i]),score(base),score(h)-score(base)])
  cols=[]
  for init in valid:
   a=[r for r in rows if r[0]==init]
   if len({r[2] for r in a})<2:continue
   cols.append(round(np.mean([r[4] for r in a if r[2]])-np.mean([r[4] for r in a]),4))
  print(kind,'rotated repair minus uniform',cols)
  print('net both signs',sum(min(y)<0<max(y) for y in [[r[4] for r in rows if r[1]==i] for i in valid]))
  print('base,all,blocks',[(i,score(model([i])),score(model(list(valid))),[score(model([i]))-score(model([i]),j) for j in range(1259,1267)]) for i in [2500]])
  (R/(kind+'-rotate.json')).write_text(json.dumps(rows))
if __name__=='__main__':main()
