"""Descriptive, not a grip estimator. Public RGB-D, FK, one slider only."""
import numpy as np
from model import axes,table,half
from rua_r08m.foundation.grip import observed_gap


def chroma_direction(reference,sample):
    """Channel-centred appearance as in PyRUA-Lean frame_diff, normalized
    per colour for shaded surfaces. No identity, lighting or slip guarantee.
    An achromatic median supplies no hue direction.
    """
    if reference is None or sample is None:return None
    x=np.asarray([reference,sample],float)
    if x.shape!=(2,3) or not np.isfinite(x).all() or np.min(x)<0 or np.max(x)>255:
        raise ValueError('invalid color sample')
    x-=x.mean(axis=1,keepdims=True)
    length=np.linalg.norm(x,axis=1)
    if not np.all(length>0):return None
    return round(float(np.clip(np.dot(x[0],x[1])/np.prod(length),-1,1)),6)


def measure(reference,frame,K,tcp,slide_m):
    rgb,z,T=frame
    gap=observed_gap(z,K,T,tcp,slide_m,rgb)
    top=gap.get('plane_height_mm_p10_50_90')
    return dict(stroke_mm=gap['slider_mm'],inside=gap['visible_inside'],
                tcp_height_mm=round(float(1000*((tcp[:3,3]-table)@axes[:,2]-half[2])),3),
                median_surface_height_mm=top[1] if top is not None else None,
                median_rgb=gap.get('median_rgb'),
                chroma_cosine=chroma_direction(reference,gap.get('median_rgb')))
