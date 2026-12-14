"""Visible RGB-D only. Estimate planar displacement of the pre-place support region."""
import cv2,numpy as np,json
from pathlib import Path
from PIL import Image
def read(p):return json.loads(p.read_text())
def cloud(d,c):
    z=d[c+'_z'];K=d[c+'_K'];T=d[c+'_T'];y,x=np.indices(z.shape)
    return np.stack([(x-K[0,2])*z/K[0,0],(y-K[1,2])*z/K[1,1],z],2)@T[:3,:3].T+T[:3,3]
def track(b,a,mask,c='agentview'):
    p,q=cloud(b,c),cloud(a,c)
    if not np.allclose(b[c+'_T'],a[c+'_T']):return dict(status='camera_changed')
    # Compare elevated visible structure. Trimmed nearest-neighbor score handles new contents.
    src=p[mask & np.isfinite(p).all(2)]
    floor=float(b['surface'])
    src=src[src[:,2]>floor+.02]
    if len(src)<100:return dict(status='sparse')
    from scipy.spatial import cKDTree
    top=np.percentile(src[:,2],95)
    src=src[src[:,2]>top-.035][::2]
    dst=q[np.isfinite(q).all(2)&(q[:,:,2]>top-.045)&(q[:,:,2]<top+.015)]
    if len(src)<40 or len(dst)<40:return dict(status='sparse')
    # Search planar shifts with a nearest-neighbor support score.
    tree=cKDTree(dst)
    def score(x):
        return (tree.query(src+x,distance_upper_bound=.009)[0]<.009).mean()
    grid=np.mgrid[-.15:.151:.01,-.15:.151:.01].reshape(2,-1).T
    shifts=np.c_[grid,np.zeros(len(grid))]
    scores=np.array([score(x) for x in shifts])
    i=scores.argmax();x=shifts[i];gap=scores[i]-scores[np.linalg.norm(shifts-x,axis=1)>.03].max()
    return dict(status='estimated' if scores[i]>=.5 and gap>=.08 else 'ambiguous',xy_mm=np.round(x[:2]*1000).tolist(),match=round(float(scores[i]),3),static=round(float(score(np.zeros(3))),3),margin=round(float(gap),3),points=len(src))
def frames(p):
    calls=read(p/'events.json')['calls']
    g=next(x for x in calls if x['tool']=='execute_grasp_attempt' and 'after' in x['result'])
    f=next(x for x in calls if x['tool']=='place_on_support' and 'after' in x['result'])
    if 'args' in f:oid=f['args']['target_id']
    else:oid=next(json.loads(x['function']['arguments'])['target_id'] for m in read(p/'history.json') for x in m.get('tool_calls',[]) if x['id']==f['id'])
    row=read(p/(oid+'.json'));c=row['source']['camera']
    if c!='agentview':raise ValueError(c)
    def frame(i):
        for path in sorted(p.glob('*.npz'),key=lambda x:int(x.stem)):
            with np.load(path) as a:
                if c in a and int(a['steps'])==i:return dict(a)
        raise ValueError('no RGB-D')
    b,a=[frame(x['result']['after']['steps']) for x in (g,f)]
    return b,a,track(b,a,np.array(Image.open(p/(oid+'.png')))>0,c)
if __name__=='__main__':
    import sys
    for name in sys.argv[1:]:
        b,a,result=frames(Path('runs')/name)
        print(name,result)
