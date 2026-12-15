from pathlib import Path
import json,sys,numpy as np
def get(root,key):
 p=root/json.loads((root/(key+'.json')).read_text())['run']
 return p,(p/'evaluation/trace.jsonl').read_bytes().splitlines()
for f in sorted(Path('runs').glob('31*.json')):
 r=json.loads(f.read_text())
 key=f.stem;pre,mode=key.rsplit('_',1)
 p,t=get(f.parent,key)
 b,u=get(f.parent,pre+'_low')
 n=int(np.load(b/'4.npz')['steps'])
 if mode in ('low','k0'):
  _,old=get(Path(sys.argv[1]),pre+('_low' if mode=='low' else '_slow'))
  assert t==old,key
 if mode!='low':
  k=int(mode[1:])
  assert r['switch']==n+k and u[:n+k]==t[:n+k]
  if k:assert json.loads((p/'evaluation/interrupt.json').read_text())[0]==n+k
 print(key,n,r.get('switch'),next((j for j,(a,c) in enumerate(zip(t,u),1) if a!=c),None),len(t))
for i in (3103,3104):
 a,b=[np.load(get(Path('runs'),f'{i}_{m}_45_low')[0]/'5.npz')['history'] for m in ('0.8','0.12')]
 print(i,'paired translation difference um',np.linalg.norm(a[:12,:3]-b[:12,:3],axis=1)*1e6)
