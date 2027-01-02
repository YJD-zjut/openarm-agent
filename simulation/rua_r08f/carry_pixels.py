"""Compare public D415 samples with two optical hypotheses.

No command, contact classifier, force signal, object ID, or synthesized depth.
Evaluate the *same observed surface* at rest and transformed by encoder FK.
"""
import numpy as np
from general09 import patches
from model import K
from vision import project
from .target_track import PatchTrack,table_optics,ASSOCIATION_M
from .upstream.bop_project import project_pts
from .upstream.bop_visibility import _estimate_visib_mask


def validate(T):
    T=np.asarray(T,dtype=float)
    if (T.shape!=(4,4) or not np.isfinite(T).all()
            or not np.allclose(T[3],[0,0,0,1],atol=1.e-10,rtol=0)
            or abs(np.linalg.det(T[:3,:3])-1)>1.e-7
            or not np.allclose(T[:3,:3].T@T[:3,:3],np.eye(3),atol=1.e-7,rtol=0)):
        raise ValueError('invalid measured transform')
    return T


def raster(pts,T,intr,shape):
    # Use camera coordinates for the projection. Keep one predicted visible
    # depth per pixel even when multiple measured source pixels project to it.
    coords=(pts-T[:3,3])@T[:3,:3]
    ids=np.flatnonzero(np.isfinite(coords).all(axis=1)&(coords[:,2]>.05)&(coords[:,2]<5.))
    uv=project_pts(coords[ids],intr,np.eye(3),np.zeros((3,1)))
    x,y=np.rint(uv).astype(int).T
    on=(x>=0)&(y>=0)&(x<shape[1])&(y<shape[0])
    x,y,ids=x[on],y[on],ids[on]
    order=np.argsort(coords[ids,2],kind='stable')
    _,k=np.unique((y*shape[1]+x)[order],return_index=True)
    indices=order[k]
    y,x,ids=y[indices],x[indices],ids[indices]
    scale=np.sqrt(1+((x-intr[0,2])/intr[0,0])**2+((y-intr[1,2])/intr[1,1])**2)
    return (y,x),coords[ids,2]*scale,scale,int(len(pts)-on.sum())


def tally(frame,projection,item,std):
    rgb,z,_=frame
    k,want,scale,lost=projection
    actual=z[k]*scale
    valid=np.isfinite(actual)&(actual>0)
    visible=valid&_estimate_visib_mask(actual,want,ASSOCIATION_M,visib_mode='bop18')
    far=visible&(actual>want+ASSOCIATION_M)
    aligned=visible&~far
    same=np.all(abs(rgb[k].astype(float)-item['rgb'])<=std,axis=1)
    matched=aligned&same
    n=len(actual)
    return dict(pixels=n,outside=lost,missing=int((~valid).sum()),nearer=int((valid&~visible).sum()),
            farther=int(far.sum()),other_rgb=int((aligned&~same).sum()),matched=int(matched.sum()))


def majority(reading):
    # Leaving the field of view or losing a depth sample is not confirmation.
    return 2*reading['matched']>reading['pixels']+reading['outside']


class CarryPixels:
    def __init__(self,frame,key,at,tcp,*,seeds=None):
        self.camera=validate(frame[2]).copy()
        self.intr=table_optics(self.camera)[0]
        self.inv=np.linalg.inv(validate(tcp))
        self.shape=frame[1].shape
        self.last=at
        self.key=key
        if not key or not np.isfinite(at):raise ValueError('missing anchor')
        if seeds is None:
            views=patches(frame,'d415',members=(masks:=[]))
            seeds=[(v,PatchTrack(frame,key,i,v,k),k) for i,(v,k) in
                   enumerate(zip(views,masks,strict=True)) if not v['edge']]
        xyz=project(frame[1],self.camera,K['d415'])
        self.patches=[]
        for v,tr,k in seeds:
            if (v['edge'] or tr.source!=key or len(k[0])!=v['pixels'] or
                    not np.isfinite(xyz[k]).all() or not np.all(frame[1][k]>0)):
                raise ValueError('invalid source support')
            pts=xyz[k]
            origin=raster(pts,self.camera,self.intr,self.shape)
            if (origin[3] or len(origin[1])!=len(pts) or
                    not np.array_equal(np.sort(np.ravel_multi_index(origin[0],self.shape)),
                                       np.sort(np.ravel_multi_index(k,self.shape)))):
                raise ValueError('source reprojection mismatch')
            self.patches.append((v,tr,pts,origin))

    def observe(self,frame,sid,at,tcp):
        if (not sid or sid==self.key or not np.isfinite(at) or at<=self.last or
                frame[0].shape!=(*self.shape,3) or frame[1].shape!=self.shape or
                not np.allclose(self.camera,validate(frame[2]),atol=1.e-10,rtol=0)):
            raise ValueError('unbound D415 history')
        self.last=at
        A=validate(tcp)@self.inv
        rows=[]
        for v,tr,pts,origin in self.patches:
            pred=pts@A[:3,:3].T+A[:3,3]
            shift=float(np.linalg.norm((pred-pts).mean(axis=0)))
            still=tally(frame,origin,v,tr.anchor.color_std)
            moved=tally(frame,raster(pred,self.camera,self.intr,self.shape),v,tr.anchor.color_std)
            a,b=majority(still),majority(moved)
            hypothesis=('small_motion' if shift<=ASSOCIATION_M else
                        'ambiguous' if a and b else 'at_anchor' if a else
                        'follows_tcp' if b else 'unknown')
            rows.append(dict(index=tr.index,shift_mm=shift*1000,stationary=still,rigid=moved,
                             optical=hypothesis))
        return rows
