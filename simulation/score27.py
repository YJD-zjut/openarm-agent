from learn025 import features,read,R,np,eff,json,time,sys
train=range(2502,2518)
test=range(3200,3216)
fit=read(R/'fit.json')
def predict():
 out={}
 for m in ['base','paired','cross','swap']:
  rows=list(map(json.loads,open(R/(m+'.jsonl'))))
  data={(x['i'],x['g'],x['rev']):x['choice'] for x in rows}
  assert len(data)==len(rows)==(128 if m=='base' else 96)
  print(m,'fit',sum(eff(fit,i,data[i,g,0])==[g] for i in train for g in (0,1)))
  for rev in [0,1]:
   out[m+str(rev)]=[[data[i,g,rev] for g in (0,1)] for i in test]
   margins={(x['i'],x['g']):(1-2*rev)*(x['logits'][0]-x['logits'][1]) for x in rows if x['rev']==rev}
   out[m+'Joint'+str(rev)]=[[int(margins[i,0]<margins[i,1])^g for g in (0,1)] for i in test]
   if m=='base':out['name'+str(rev)]=[[data[i,2,rev]^g for g in (0,1)] for i in test]
 for k in ['hsv','rgb']:
  start=time.monotonic()
  bank=np.array([features(i,k)[[eff(fit,i,0)[0],eff(fit,i,1)[0]]] for i in train])
  out[k]=[]
  for i in test:
   s=(bank@features(i,k).T).max(axis=0)
   j=int(s[1,0]+s[0,1]>s[0,0]+s[1,1])
   out[k].append([j,1-j])
  print(k,'sec',time.monotonic()-start)
 out['left']=[[0,0]]*16
 with open(R/'choices.json','x') as f:json.dump(out,f)
def score():
 y=read(R/'test.json')
 assert len(y)==32
 runs=[read(R/(k+'.json')) for k in y]
 print('actual',sum(bool(v['lift']) for v in y.values()),sum(r['end']['steps'] for r in runs),sum(r['wall'] for r in runs),max(r['pixel_mae'] for r in runs))
 print('both possible',sum(sorted([eff(y,i,j) for j in [0,1]])==[[0],[1]] for i in test))
 a=read(R/'choices.json')
 print('arm hits both swapGoal swapScene gain loss steps bothOptions agreeOptions')
 def marks(b):
  return np.array([[eff(y,i,j)==[g] for g,j in enumerate(row)] for i,row in zip(test,b,strict=True)])
 for m,b in a.items():
  h=marks(b);base=marks(a['base'+str(int(m.endswith('1')))])
  steps=sum(read(R/(str(i)+'LR'[j]+'.json'))['end']['steps'] for i,row in zip(test,b) for j in row)
  alt=m[:-1]+'1'
  print(m,h.sum(),h.all(1).sum(),sum(l!=r for l,r in b),sum(l!=r for l,r in zip(b[::2],b[1::2]) for l,r in zip(l,r)),(h&~base).sum(),(~h&base).sum(),steps,*([(h&marks(a[alt])).sum(),(np.array(b)==a[alt]).sum()] if m.endswith('0') else []))
if sys.argv[1]=='predict':predict()
elif sys.argv[1]=='eval':score()
