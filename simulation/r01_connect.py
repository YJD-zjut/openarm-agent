"""Post-hoc same-frame measurement only. No labels, simulator or motion."""
import json,heapq
from pathlib import Path
import numpy as np
from PIL import Image

def measure(a,mask,box,export=False,top_only=False):
    x0,y0,x1,y1=np.rint(np.asarray(box)*384/1000).astype(int)
    roi=np.s_[y0:y1,x0:x1]
    k=a['agentview_K'];T=a['agentview_T'];z=a['agentview_z'][roi]
    y,x=np.mgrid[y0:y1,x0:x1]
    xyz=np.stack(((x-k[0,2])/k[0,0],(y-k[1,2])/k[1,1],np.ones_like(z)),axis=-1)
    pts=1000*((xyz*z[...,None])@T[:3,:3].T+T[:3,3])
    valid=np.isfinite(pts).all(axis=2)&(z>0)
    seed=valid&mask[roi]
    if not seed.any():return None
    top=valid&(y<y[seed].min())
    if top_only:valid=seed|top
    # Smallest possible largest adjacent 3-D gap to a seed pixel.
    costs=np.full(z.shape,np.inf);queue=[]
    for i,j in zip(*np.where(seed)):
        costs[i,j]=0;heapq.heappush(queue,(0,i,j))
    while queue:
        c,i,j=heapq.heappop(queue)
        if c!=costs[i,j]:continue
        for u,v in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)):
            if 0<=u<len(z) and 0<=v<z.shape[1] and valid[u,v]:
                q=max(c,float(np.linalg.norm(pts[u,v]-pts[i,j])))
                if q<costs[u,v]:
                    costs[u,v]=q;heapq.heappush(queue,(q,u,v))
    top=valid&(y<y[seed].min());height=pts[:,:,2]
    if export:return roi,seed,top,costs,height
    def upper(m):
        return round(float(np.percentile(height[m],98)),2) if m.any() else None
    return dict(mask=upper(seed),box=upper(valid),top_n=int(top.sum()),
                sweep=[dict(mm=g,upper=upper(seed|(top&(costs<=g))),added=int((top&(costs<=g)).sum()))
                       for g in (3,6,12,24)])
if __name__=='__main__':
    for p in sorted(Path('../../R01/lift08/release').glob('????-?.json')):
        d=json.loads(p.read_text());r=Path('runs')/d['run']
        with np.load(r/'1.npz') as a:
            mask=np.asarray(Image.open(r/(d['obj']['id']+'.png')))>0
            print(json.dumps(dict(key=p.stem,original=d['obj']['high_m']*1000,visible=measure(a,mask,d['box']))))
