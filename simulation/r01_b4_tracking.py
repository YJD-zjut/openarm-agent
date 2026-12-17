"""Offline geometric comparison only. Does not determine controller safety."""
import numpy as np


def compare(reference, measured):
    p=np.asarray(reference,dtype=float); q=np.asarray(measured,dtype=float)
    if p.ndim!=2 or q.ndim!=2 or len(p)<2 or len(q)<1 or p.shape[1]!=q.shape[1] or not np.isfinite(p).all() or not np.isfinite(q).all():
        raise ValueError('invalid trajectory')
    a=p[:-1];d=p[1:]-a; length=np.linalg.norm(d,axis=1)
    if np.any(length==0):raise ValueError('zero-length reference segment')
    offsets=np.r_[0,np.cumsum(length)]
    t=np.clip(np.sum((q[:,None,:]-a)*d,axis=2)/(length**2),0,1)
    projected=a[None,:,:]+t[:,:,None]*d
    distances=np.linalg.norm(q[:,None,:]-projected,axis=2)
    idx=distances.argmin(axis=1)
    near=distances[np.arange(len(q)),idx]
    progress=offsets[idx]+t[np.arange(len(q)),idx]*length[idx]
    return dict(max_cross_track=float(near.max()),end_error=float(np.linalg.norm(q[-1]-p[-1])),progress=progress.tolist(),backtrack=float(np.maximum(0,-np.diff(progress)).sum()),reference_length=float(offsets[-1]),method='nearest_segment_no_time_matching',safety='not_evaluated')
