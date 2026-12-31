"""Geometric Self evidence from a single right slider, FK, and metric RGB-D.

All distances here are descriptions, not success predicates or permissions.
The body-only mesh follows the URDF mimic relation. It cannot measure jaw
deflection, force, torque, hidden material or the actual matching object.
"""
from dataclasses import dataclass
from functools import lru_cache
import numpy as np
from model import axes, table, half
from plan import PADS, fk, mj
from rua_r08m.free_sweep import default_body


@lru_cache(maxsize=1)
def finger_limits():
    """Physical (mesh) bounds in TCP at zero stroke. No live simulator state."""
    m=default_body()
    d=mj.MjData(m)
    d.qpos[16:18]=0.
    mj.mj_fwdPosition(m,d)
    T=fk(d).copy()
    bounds=[]
    for name in sorted(PADS):
        geom=m.geom(name).id
        mid=m.geom_dataid[geom]
        assert mid>=0 and m.geom_type[geom]==mj.mjtGeom.mjGEOM_MESH
        pos=m.mesh_vertadr[mid]
        local=m.mesh_vert[pos:pos+m.mesh_vertnum[mid]].astype(float)
        xyz=local@d.geom_xmat[geom].reshape(3,3).T+d.geom_xpos[geom]
        tcp=(xyz-T[:3,3])@T[:3,:3]
        bounds.append((tcp.min(axis=0),tcp.max(axis=0)))
    left,right=sorted(bounds,key=lambda pair:pair[0][1])
    low=np.maximum(left[0],right[0])
    high=np.minimum(left[1],right[1])
    low[1],high[1]=left[1][1],right[0][1]
    if not (low[0]<high[0] and low[2]<high[2]):
        raise ValueError('finger frame')
    # Check that a positive stroke separates the fingers along TCP Y.
    for n,name in enumerate(sorted(PADS)):
        g=m.geom(name).id
        d.qpos[16:18]=0.
        mj.mj_fwdPosition(m,d)
        a=d.geom_xpos[g].copy()
        d.qpos[16:18]=m.jnt_range[16,1]
        mj.mj_fwdPosition(m,d)
        delta=(d.geom_xpos[g]-a)@T[:3,:3]
        sign=np.sign(sum(v[1] for v in bounds[n]))
        if not np.allclose(delta,[0.,sign*m.jnt_range[16,1],0.],atol=1e-8):
            raise ValueError('unexpected jaw axis')
    return low,high


def prism(slide_m):
    if not np.isfinite(slide_m):
        raise ValueError('invalid slider sample')
    lower,upper=finger_limits()
    return lower-[0,slide_m,0],upper+[0,slide_m,0]


def observed_gap(depth, K, T_base_camera, T_base_tcp, slide_m, rgb=None):
    """Intersect the calibrated visible surface with a jaw-aligned prism.

    Full finger mesh extents intersect in X/Z. Inner extrema in Y exclude
    the nominal finger envelopes. Pixels on the table or clutter may count.
    """
    z=np.asarray(depth)
    k,A,T=map(np.asarray,(K,T_base_camera,T_base_tcp))
    if z.ndim!=2 or k.shape!=(3,3) or min(k[0,0],k[1,1])<=0 or not np.isfinite(k).all():
        raise ValueError('invalid intrinsics')
    for M in (A,T):
        if (M.shape!=(4,4) or not np.isfinite(M).all() or not np.allclose(M[3],[0,0,0,1])
                or not np.allclose(M[:3,:3].T@M[:3,:3],np.eye(3),atol=1e-7)
                or np.linalg.det(M[:3,:3])<0):
            raise ValueError('pose integrity')
    lo,hi=prism(slide_m)
    result=dict(slider_mm=round(1000*slide_m,3),mimic_gap_mm=round(1000*(hi[1]-lo[1]),3))
    corners=np.stack(np.meshgrid(*np.stack([lo,hi],axis=1),indexing='ij'),axis=-1).reshape(-1,3)
    base=corners@T[:3,:3].T+T[:3,3]
    result['prism_min_table_mm']=round(float(1000*(((base-table)@axes[:,2]).min()-half[2])),2)
    local=(base-A[:3,3])@A[:3,:3]
    h,w=z.shape
    if (local[:,2]>0).all():
        uv=(local@k.T)[:,:2]/local[:,2,None]
        x0,y0=np.maximum(0,np.floor(uv.min(axis=0)).astype(int))
        x1,y1=np.minimum([w,h],np.ceil(uv.max(axis=0)).astype(int)+1)
    else:
        x0,y0,x1,y1=0,0,w,h
    result.update(valid_rays_in_bounds=0,visible_inside=0)
    if x1<=x0 or y1<=y0 or (lo>=hi).any():
        return result
    sub=z[y0:y1,x0:x1]
    y,x=np.nonzero((sub>0)&np.isfinite(sub))
    result['valid_rays_in_bounds']=int(len(x))
    if not len(x):
        return result
    u,v=x+x0,y+y0
    rays=np.c_[u,v,np.ones(len(x))]@np.linalg.inv(k).T
    pts=(rays*z[v,u,None])@A[:3,:3].T+A[:3,3]
    grip=(pts-T[:3,3])@T[:3,:3]
    inside=np.all((grip>lo)&(grip<hi),axis=1)
    result['visible_inside']=int(inside.sum())
    if not inside.any():
        return result
    quant=lambda a:np.round(np.quantile(a,[.1,.5,.9],axis=0)*1000,2).tolist()
    margin=np.minimum(grip[inside,1]-lo[1],hi[1]-grip[inside,1])
    result.update(tcp_xyz_mm_p10_50_90=quant(grip[inside]),
                  inner_plane_margin_mm_p10_50_90=quant(margin),
                  plane_height_mm_p10_50_90=quant((pts[inside]-table)@axes[:,2]-half[2]))
    if rgb is not None:
        if rgb.shape!=(h,w,3):
            raise ValueError('unregistered colour')
        result['median_rgb']=np.rint(np.median(rgb[v[inside],u[inside]],axis=0)).astype(int).tolist()
    return result


def summarize(values):
    """PyRUA SlipMonitor idea adapted to an uncalibrated opening signal.

    Report window and direction of the largest drop without transferring
    the other hand's slip thresholds, automatic interrupt or labels.
    """
    x=np.array(values,dtype=float)
    if x.ndim!=2 or x.shape[1]!=2 or not np.isfinite(x).all() or (np.diff(x[:,0])<=0).any():
        raise ValueError('ordered time series required')
    stroke=x[:,1]
    delta=np.maximum.accumulate(stroke)-stroke
    j=int(delta.argmax())
    i=int(stroke[:j+1].argmax())
    return dict(samples=len(x),start_s=x[0,0],end_s=x[-1,0],
                min_mm=round(1000*float(stroke.min()),4),max_mm=round(1000*float(stroke.max()),4),
                peak_closing_change_mm=round(1000*float(delta[j]),4),
                over_sim_s=[x[i,0],x[j,0]] if delta[j]>0 else None,
                command_effect_or_slip=None)


SCOPE=('One slider, symmetric mimic assumption. Counts are visible depth points in a box '
       'between nominal finger envelopes. May include table, robot or other objects. '
       'Zero points can reflect occlusion. No load, support, release, slip or identity verdict.')
