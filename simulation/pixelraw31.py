import numpy as np,cv2,json
from pathlib import Path
from PIL import Image
R=Path('runs')
for k in ['P7','J7','P8','J8']:
 y=np.asarray(Image.open('../../'+k+'.png'))>0
 x=np.load(R/'raw31'/(k+'.npy'))
 def read(p):return json.loads(p.read_text())
 p=R/read(R/'QA18f'/k/'run.json')['run']
 a=json.loads(read(p/'1.response.json')['choices'][0]['message']['tool_calls'][0]['function']['arguments'])
 l,t,r,d=np.rint(np.array(a['box'])*.384).astype(int)
 print(k,'inROI',y[t-7:d+7,l-7:r+7].sum(),'target',y.sum(),'hit',int((y&(x>=.5)).sum()),'max',x[y].max())
 i,l,s,_=cv2.connectedComponentsWithStats((x>=.5).astype('uint8'))
 print(sorted([(int(s[j,4]),int((y&(l==j)).sum())) for j in range(1,i) if s[j,4]>=20],reverse=True))
 for mode in ('RB','RD'):
  root=R/read(R/(mode+'18f')/k/'run.json')['run'];v=read(root/'events.json')
  print(mode,v.get('sizes'),v.get('stop'),v['calls'][1]['result'].get('preview_error') if len(v['calls'])>=2 else None)
