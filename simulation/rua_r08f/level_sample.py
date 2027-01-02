"""Ravens' free-pixel proposal on measured level surfaces only.

Use its eroded placement mask, probability sampling and pixel conversion
without Ravens' object identities, perfect rendering, rewards or orientation
choice. No privileged scene, release permission or motion selection.
"""
import math
import cv2
import numpy as np
from model import axes,half
from .area import sample_points
from .support_map import PIXEL,BAND,ORIGIN,cell
from .upstream.ravens_sampling import sample_distribution,pix_to_xyz


def usable(h,span):
    if (len(span)!=2 or not np.isfinite(span).all() or not 0<min(span)<=max(span)<=.22 or
            h.shape!=tuple(np.rint(2*half[1::-1]/PIXEL).astype(int))):
        raise ValueError('expected measured tabletop')
    # Adapt Ravens Task.get_random_pose to the odd window already reported
    # by support_map. Unknown depth is never counted as seen tabletop.
    width=2*math.ceil(math.hypot(*span)/(2*PIXEL))+1
    free=(np.isfinite(h)&(np.abs(h)<=BAND)).astype(np.uint8)
    free[0,:],free[:,0],free[-1,:],free[:,-1]=0,0,0,0
    return cv2.erode(free,np.ones((width,width),np.uint8),
                     borderType=cv2.BORDER_CONSTANT,borderValue=0)


def propose(h,span,*,seed=3):
    valid=usable(h,span)
    n=min(int(valid.sum()),len(sample_points()))
    if not n:return np.empty((0,2),dtype=float)
    # Match the testbed's local proposal seed, never the actor or planner RNG.
    pixels=np.atleast_2d(sample_distribution(valid.astype(np.float64),n,
                           rng=np.random.default_rng(seed)))
    # Adjust Ravens' pixel origin to cell centers. Base and table are
    # different frames. The action XY keeps millimetre precision.
    bounds=np.column_stack((-half,half))+np.array([PIXEL/2,PIXEL/2,0.])[:,None]
    coords=[pix_to_xyz(p,h,bounds,PIXEL,skip_height=True) for p in pixels]
    xy=np.round((ORIGIN+np.array(coords)@axes.T)[:,:2],3)
    if not all(np.array_equal(cell(pos),p[::-1]) for pos,p in zip(xy,pixels,strict=True)):
        raise ValueError('rounded pixel mismatch')
    return xy
