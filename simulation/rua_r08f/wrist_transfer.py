"""Wrist-to-chest transfer of a measured top. Vision and FK only.

A consistent depth projection does not prove identity, contact, a rigid grasp
or a free path. Compare two hypotheses on each new exposure. A ray behind
the top disagrees with its hypothesized depth even if BOP marks it visible.
"""
from types import SimpleNamespace
import numpy as np
from model import K
from vision import project
from rua_r08m.visible_change import frozen,rays
from .carry_pixels import validate
from .target_track import table_optics,ASSOCIATION_M
from .upstream.bop_visibility import _estimate_visib_mask
from .optical_grip import chroma_direction


def depth_test(points,frame,reference,*,intr=None):
    rgb,z,T=frame
    if intr is None:intr=table_optics(T)[0]
    sensor=SimpleNamespace(T=validate(T),depth=z,K=intr)
    inside,n,ids,x,y,dz=rays(points,sensor)
    scale=np.sqrt(1+((x-intr[0,2])/intr[0,0])**2+((y-intr[1,2])/intr[1,1])**2)
    actual=z[y,x]*scale
    proposed=actual-dz*scale
    visible=_estimate_visib_mask(actual,proposed,ASSOCIATION_M,visib_mode='bop18')
    behind=visible&(actual>proposed+ASSOCIATION_M)
    same=visible&~behind
    median=np.median(rgb[y[same],x[same]],axis=0).tolist() if same.any() else None
    return dict(projected=inside,pixels=n,outside=len(points)-inside,missing=n-len(ids),
                nearer=int((~visible).sum()),farther=int(behind.sum()),matched=int(same.sum()),
                median_rgb=median,chroma_cosine=chroma_direction(reference,median))


def supported(count):
    return 2*count['matched']>count['pixels']+count['outside']


def wrist_points(frame,mask,item):
    y,x=mask
    rgb,z,T=frame
    if (item['edge'] or len(y)!=item['pixels'] or not len(y) or
            not np.isfinite(z[mask]).all() or not np.all(z[mask]>0)
            or not np.array_equal(np.median(rgb[mask],axis=0),item['rgb'])):
        raise ValueError('invalid measured wrist patch')
    return frozen(project(z,validate(T),K['d435'])[mask])


class Transfer:
    def __init__(self,points,rgb,close,start):
        close,start=map(validate,(close,start))
        self.reference=rgb
        self.tcp=frozen((points-close[:3,3])@close[:3,:3])
        if (self.tcp.ndim!=2 or self.tcp.shape[1]!=3 or not len(self.tcp)
                or not np.isfinite(self.tcp).all()):
            raise ValueError('missing wrist measurements')
        self.anchored=self.predict(start)

    def predict(self,tcp):
        return self.tcp@tcp[:3,:3].T+tcp[:3,3]

    def compare(self,frame,tcp,*,intr=None):
        now=self.predict(validate(tcp))
        shift=float(np.linalg.norm((now-self.anchored).mean(axis=0)))
        moving=depth_test(now,frame,self.reference,intr=intr)
        fixed=depth_test(self.anchored,frame,self.reference,intr=intr)
        a,b=supported(moving),supported(fixed)
        outcome=('small_motion' if shift<=ASSOCIATION_M else
                 'ambiguous' if a and b else 'follows_tcp' if a else
                 'at_anchor' if b else 'unknown')
        return dict(shift_mm=1000*shift,optical=outcome,moving=moving,fixed=fixed)
