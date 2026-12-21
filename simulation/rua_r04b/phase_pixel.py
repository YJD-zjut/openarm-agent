"""Empirical subpixel depth sampling diagnostic. No override of camera parameters."""
from pathlib import Path
import sys,os,json,hashlib
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.optimize import least_squares
from rua_r04a.panda_files import archive
from rua_e.tasks import task

def extract(tag):
    d=Path(sys.argv[2])/'r04b_checks'/tag
    path=Path(sys.argv[1])/'r03c_data'/tag
    fs,_,_,data=archive(path)
    samples={round(r['time']*20):r for r in data('a11.jsonl') if r['terminal']}
    cfg=task('E02','hold')[0]
    seen=set()
    for pkt in json.loads((d/'index.json').read_bytes()):
        k=pkt['step']
        if k in seen:continue
        seen.add(k)
        f=d/pkt['source']
        assert fs[f.name]==pkt['source_sha256'] and hashlib.sha256(f.read_bytes()).hexdigest()==pkt['extracted_sha256']
        with np.load(f) as pack:
            for cam in ('agentview','robot0_eye_in_hand'):
                K,T,z=[pack[cam+s] for s in ('_K','_T','_z')]
                y,x=np.indices(z.shape)
                rays=np.stack([x,y,np.ones_like(x)],axis=-1)
                for j,b in enumerate(('19','21')):
                    obj=samples[k]['objects'][b]
                    rot=Rotation.from_quat(np.roll(obj['quat'],-1)).as_matrix().T
                    size=np.array(cfg['shapes09'][j][1])/2
                    o=rot@(T[:3,3]-obj['xyz'])
                    M=rot@T[:3,:3]@np.linalg.inv(K)
                    v=rays@M.T
                    for axis in range(3):
                        if abs(o[axis])<=size[axis]:continue
                        face=np.sign(o[axis])*size[axis]-o[axis]
                        with np.errstate(divide='ignore',invalid='ignore'):
                            a=face/v[:,:,axis]
                            q=o+v*a[:,:,None]
                        keep=a>0
                        for t in set(range(3))-{axis}:keep&=abs(q[:,:,t])<size[t]
                        # One-pixel geometric erosion only, no depth-agreement filter.
                        inner=np.zeros_like(keep)
                        inner[1:-1,1:-1]=np.lib.stride_tricks.sliding_window_view(keep,(3,3)).all(axis=(2,3))
                        if not inner.any():continue
                        yield tag,k,cam,b,axis,v[:,:,axis][inner],M[axis,:2],face,z[inner]
groups=list(extract('R04S151'))+list(extract('R04S152'))
def residual(g,p):return (g[8]-g[7]/(g[5]+g[6]@p))*1000
train=[g for g in groups if g[0]=='R04S151' and g[1]==10 and g[2]=='agentview']
fit=least_squares(lambda p:np.concatenate([residual(g,p) for g in train]),[.5,.5],loss='soft_l1',f_scale=.05)
print('initial fixed train',fit.x,'rank',np.linalg.matrix_rank(fit.jac))
def describe(x):
    return [len(x),*np.round(np.percentile(abs(x),[50,90,99]),5).tolist()]
for name,rows in [('train',train),('later_fixed',[g for g in groups if g[0]=='R04S152' and g[1]>10 and g[2]=='agentview']),('wrist',[g for g in groups if g[0]=='R04S152' and g[2]!='agentview'])]:
    if rows:
        print(name,[describe(np.concatenate([residual(g,p) for g in rows])) for p in ([0,0],[.5,.5],fit.x)])
out=[dict(tag=g[0],k=g[1],cam=g[2],body=g[3],axis=g[4],summary=[describe(residual(g,p)) for p in ([0,0],[.5,.5],fit.x)]) for g in groups]
(Path(os.environ['R04_OUTPUT'])/'geometry.json').write_text(json.dumps(out))
