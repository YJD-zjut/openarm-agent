"""Two-ended completion of a visible, shortened rectangular patch after a stop.

This estimates a *possible* surface for approach planning. It never replaces a
measurement. Inputs are the prior selected patch, the fresh public D415 view
and the colour tolerance of the registered PyRUA anchor. No label or pose.
"""
import numpy as np
from model import K,axes
from plan import Rot
from .target_track import ASSOCIATION_M
from .upstream.bop_visibility import _estimate_visib_mask


def rays(item,axis,sign,amount,T,dim):
    """Camera pixel centres in each proposed hidden strip, eroded for edge uncertainty."""
    top=np.asarray(item['top'])
    R=axes@Rot.from_euler('z',item['yaw']).as_matrix()
    k=K['d415']
    # Examine the unobserved part only, including neither fitted edge.
    span=np.array(item['span'])
    delta=sign*R[:,axis]
    middle=top+delta*(span[axis]+amount)/2
    span[axis]=amount
    corners=middle+np.array([[-1,-1],[-1,1],[1,-1],[1,1]])*(span/2)@R[:,:2].T
    cam=(corners-T[:3,3])@T[:3,:3]
    if cam[:,2].min()<=0:
        return None
    px=cam[:,:2]/cam[:,2:]*[k['fx'],k['fy']]+[k['ppx'],k['ppy']]
    if (px<0).any() or (px>=dim[::-1]).any():
        return None
    u0,v0=np.floor(px.min(axis=0)).astype(int)
    u1,v1=np.ceil(px.max(axis=0)).astype(int)
    v,u=np.mgrid[v0:v1,u0:u1].reshape(2,-1)
    optical=np.column_stack(((u+.5-k['ppx'])/k['fx'],(v+.5-k['ppy'])/k['fy'],np.ones(u.size)))
    base=optical@T[:3,:3].T
    origin=T[:3,3]-middle
    dz=base@R[:,2]
    if np.any(dz>=0):
        return None
    predicted=-(origin@R[:,2])/dz
    metric=(origin+predicted[:,None]*base)@R[:,:2]
    inside=(np.abs(metric)<(span-ASSOCIATION_M)/2).all(axis=1)
    return (v[inside],u[inside]),predicted[inside],np.linalg.norm(optical[inside],axis=1)


def strips(prior,item):
    short,long=sorted(prior['span'])
    if long-short<ASSOCIATION_M:
        return
    for i,w in enumerate(item['span']):
        amount=long-w
        if amount>ASSOCIATION_M and abs(item['span'][1-i]-short)<ASSOCIATION_M:
            for sign in (-1,1):
                yield i,sign,amount


def eligible(prior,item,std):
    return (not prior['edge'] and not item['edge'] and
            abs(prior['height']-item['height'])<ASSOCIATION_M and
            np.all(np.abs(np.subtract(prior['rgb'],item['rgb']))<=std))


def hypotheses(prior,std,frame,views,index):
    """Keep all supported directions for one compatible measured patch."""
    rgb,z,T=frame
    item=views[index]
    if not eligible(prior,item,std):
        return [],[]
    if not any(strips(prior,item)):
        return [],[]
    if any(j!=index and eligible(prior,v,std) and (any(strips(prior,v)) or
           np.max(abs(np.sort(v['span'])-np.sort(prior['span'])))<ASSOCIATION_M)
           for j,v in enumerate(views)):
        return [],[]
    records=[]
    choices=[]
    for axis,sign,amount in strips(prior,item):
        rec=dict(axis=axis,sign=sign,missing_mm=float(amount*1000),supported=False)
        records.append(rec)
        region=rays(item,axis,sign,amount,T,z.shape)
        if region is None:
            continue
        indices,expected,scale=region
        actual=z[indices]*scale
        proposed=expected*scale
        valid=np.isfinite(actual)&(actual>0)&np.isfinite(proposed)&(proposed>0)
        visible=_estimate_visib_mask(actual,proposed,ASSOCIATION_M,visib_mode='bop18')
        behind=int(np.count_nonzero(valid&(actual>proposed+ASSOCIATION_M)))
        nearer=int(np.count_nonzero(valid&~visible))
        rec.update(pixels=int(actual.size),invalid=int(np.count_nonzero(~valid)),
                   behind=behind,foreground=nearer)
        if not valid.all() or behind or nearer<=actual.size/2:
            continue
        rec['supported']=True
        span=list(item['span'])
        span[axis]+=amount
        unit=(axes@Rot.from_euler('z',item['yaw']).as_matrix())[:,axis]
        top=item['top']+unit*(amount*sign/2)
        choices.append(dict(item,top=top.tolist(),span=span))
    return choices,records


def complete(prior,std,frame,views,index):
    choices,records=hypotheses(prior,std,frame,views,index)
    return (choices[0] if len(choices)==1 else None),records
