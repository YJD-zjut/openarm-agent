"""Panda depth evidence from measured pixels and the robot's pad geometry.

Like GPD's hand crop and closing region, keep lateral extent, depth and
approach direction separate. No object labels, normal completion, friction,
hidden volume test, pose generation, selection or change of permissions.
"""
import numpy as np


def corridor(center,frame,half,hand,points):
    """Signed distance past the nearest visible surface along TCP +Z.

    The projection ignores samples behind the hand. Positive means the
    *distal edge* would reach farther along the approach than that sample.
    """
    cloud=np.asarray(points,float)
    if cloud.ndim!=2 or cloud.shape[1]!=3 or not np.isfinite(cloud).all():
        raise ValueError('invalid depth')
    d=(cloud-center)@frame
    back=(hand-center)@frame[:,2]
    if not np.isfinite(back) or back>=-half[2]:
        raise ValueError('palm frame')
    r=d[(np.abs(d[:,:2])<=half[:2]).all(axis=1)&(d[:,2]>back)]
    if not len(r):
        return dict(visible=0,past_mm=None,in_gap=0)
    return dict(visible=len(r),past_mm=float(1000*(half[2]-r[:,2].min())),
                in_gap=int(np.count_nonzero(abs(r[:,2])<=half[2])))


def project(s,views):
    """Use the FK of the actual two boxes, not a fixed world height."""
    m,d=s.m,s.d
    wrist=m.body('robot0_right_hand').id
    axis=d.xmat[wrist].reshape(3,3)[:,2]
    p=[m.geom('gripper0_finger%d_pad_collision'%i).id for i in (1,2)]
    if not all(m.geom_type[i]==6 for i in p):
        raise ValueError('box pads only')
    a,b=d.geom_xpos[p]
    length=np.linalg.norm(b-a)
    if not np.isfinite(length) or length<=0:raise ValueError('invalid pad span')
    jaw=(b-a)/length
    frame=np.column_stack((np.cross(jaw,axis),jaw,axis))
    if not np.allclose(frame.T@frame,np.eye(3),atol=1e-7,rtol=0):
        raise ValueError('unaligned approach')
    extent=[]
    for i in p:
        R=frame.T@d.geom_xmat[i].reshape(3,3)
        if not np.allclose(abs(R).max(axis=0),1.,atol=1e-7,rtol=0):
            raise ValueError('non-axial pad')
        extent.append(abs(R)@m.geom_size[i])
    if not np.allclose(*extent,atol=1e-7,rtol=0):
        raise ValueError('unequal pads')
    half=extent[0].copy()
    half[1]=length/2-half[1]
    center=(a+b)/2
    if not np.isfinite(np.r_[half,center]).all() or np.any(half<=0):
        raise ValueError('closed pad faces')
    return dict(distal_m=(center+half[2]*axis).tolist(),approach=axis.tolist(),
                pad_depth_mm=float(half[2]*2000),gap_mm=float(half[1]*2000),
                cameras={k:corridor(center,frame,half,d.xpos[wrist],v) for k,v in views.items()})


def describe(x):
    return dict(edge_past_visible_mm={k:None if v['past_mm'] is None else round(v['past_mm'],1)
                                      for k,v in x['cameras'].items()},
                pad_depth_mm=round(x['pad_depth_mm'],1),
                meaning='At the estimated stop, positive = pad tips extend past the nearest visible surface '
                        'in the closing strip along TCP +Z, negative = short of it. Null = unseen. '
                        'Any surface, possibly table or clutter. Does not prove a side grip.')
