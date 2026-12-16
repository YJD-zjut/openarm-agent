"""Post-hoc visible sensor audit, never a candidate selector."""
import json,numpy as np
from pathlib import Path
from PIL import Image
for p in sorted(Path('../../R01/lift08/release').glob('????-0.json')):
    d=json.loads(p.read_text());r=Path('runs')/d['run']
    a=np.load(r/'1.npz')
    mask=np.array(Image.open(r/(d['obj']['id']+'.png')))>0
    y,x=np.indices(mask.shape)
    l,t,h,b=np.rint(np.array(d['box'])*384/1000).astype(int)
    k=a['agentview_K'];m=a['agentview_T'];z=a['agentview_z']
    height=m[2,3]+z*(m[2,0]*(x-k[0,2])/k[0,0]+m[2,1]*(y-k[1,2])/k[1,1]+m[2,2])
    top=(x>=l)&(x<h)&(y>=t)&(y<np.where(mask)[0].min())&np.isfinite(height)
    print(p.stem,int(top.sum()),np.percentile(height[top]*1000,[50,90,98]).round(2) if top.any() else [],d['obj']['high_m']*1000)
