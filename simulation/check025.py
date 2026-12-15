"""Exploratory shortcut audit. Uniform tie breaking in expectation."""
from learn025 import *
def main():
 for i in range(2500,2534):
  a,b=[read(R/(str(i)+s+'.json')) for s in 'LR']
  traces=[(R/r['run']/'evaluation/trace.jsonl').read_text().splitlines() for r in [a,b]]
  assert traces[0][:10]==traces[1][:10] and min(map(len,traces))>10
  for r in (a,b):assert r['pixel_mae']<=1
 print('paired resets',34)
 for kind in ('rgb','gray','hsv'):
  rot=read(R/(kind+'-rotate.json'))
  x={i:features(i,kind) for i in cases('fit')}
  results=[]
  for i in x:
   a=np.array([r for r in rot if r[0]==i])
   if len(set(a[:,2]))<2:continue
   candidates=a[:,1]
   # Assignment novelty: distance to most similar matching, no class label
   u=np.array([[np.trace((x[i]@x[j].T)[:,::v]) for v in (1,-1)] for j in candidates])
   groups=[np.ones(len(a),bool),a[:,2]==1,(candidates%2)!=(i%2),u.max(1)==u.max(1).min(),np.abs(u[:,0]-u[:,1])==np.abs(u[:,0]-u[:,1]).min()]
   results.append([g.dot(a[:,4])/sum(g) for g in groups])
  print(kind,'random/repair/opposite assignment/novel/uncertain',np.round(np.mean(results,axis=0),3) if results else 'no contrast')
  r=[r for r in rot if r[0]==2500]
  print('2500 opposite side',np.mean([x[4] for x in r if x[1]%2]))
  for g in [0,1]:
   changes=[j for j in x if (v:=[n for i,k,f,_,n in rot if k==j and f==g]) and min(v)<0<max(v)]
   print('opposite signs given same immediate repair',g,changes)
   if changes:print([r for r in rot if r[1]==changes[0] and r[2]==g][:16])
if __name__=='__main__':main()
