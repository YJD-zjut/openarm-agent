"""Visible surface envelope under an explicit translation. No model, XML or actuator."""
import numpy as np
from bridge11 import MetricView

def points(packet,camera,mask):
    z=packet[camera+'_z'];k=packet[camera+'_K'];t=packet[camera+'_T']
    mask=np.asarray(mask)
    if mask.dtype!=bool or mask.shape!=z.shape:
        raise ValueError('explicit same-image boolean region required')
    view=MetricView(packet[camera],z,t,
        dict(fx=k[0,0],fy=k[1,1],ppx=k[0,2]+.5,ppy=k[1,2]+.5),
        'offline',camera,'libero','world')
    selected=view.xyz[mask & view.valid & np.isfinite(z) & (z>0)]
    return selected[np.isfinite(selected).all(axis=1)]

def intervals(moving,environment,delta):
    arrays=[np.asarray(x,dtype=float) for x in (moving,environment)]
    delta=np.asarray(delta,dtype=float)
    if delta.shape!=(3,) or not np.isfinite(delta).all():
        raise ValueError('finite world translation required')
    for a in arrays:
        if a.ndim!=2 or a.shape[1]!=3 or not len(a) or not np.isfinite(a).all():
            raise ValueError('nonempty finite xyz surface required')
    moving,environment=arrays
    lo,hi=moving.min(0),moving.max(0)
    other_lo,other_hi=environment.min(0),environment.max(0)
    enter,leave=0.,1.
    for axis in range(3):
        if delta[axis]==0:
            if hi[axis]<other_lo[axis] or lo[axis]>other_hi[axis]:
                return dict(overlap_interval=None,scope='Visible AABBs only. No overlap is not clearance.')
        else:
            a=(other_lo[axis]-hi[axis])/delta[axis]
            b=(other_hi[axis]-lo[axis])/delta[axis]
            enter=max(enter,min(a,b));leave=min(leave,max(a,b))
    return dict(overlap_interval=[float(enter),float(leave)] if enter<=leave else None,
                moving_bounds_m=[lo.tolist(),hi.tolist()],
                environment_bounds_m=[other_lo.tolist(),other_hi.tolist()],
                scope='Visible-surface AABB interval under assumed rigid translation, not collision or object identity. Unseen geometry and slip unknown.')
