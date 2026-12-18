"""Visible samples between the two predicted inner fingertip faces. No object labels."""
import numpy as np
from r01_a11_guard import PAD

def aperture(m,d,cloud):
    def box(g):
        R=d.geom_xmat[g].reshape(3,3)
        c=d.geom_xpos[g]+R@m.geom_aabb[g,:3]
        return c,R,m.geom_aabb[g,3:]
    a,b=map(box,PAD)
    axis=b[0]-a[0]
    span=np.linalg.norm(axis)
    if span<=0:return None
    axis=axis/span
    lo,hi=0.,float(span)
    points=cloud-a[0]
    along=points@axis
    inside=np.ones(len(points),bool)
    for i,(c,R,h) in enumerate((a,b)):
        proj=axis@R
        j=int(np.argmax(abs(proj)))
        if not np.isclose(abs(proj[j]),1.):return None
        if i==0:lo+=h[j]
        else:hi-=h[j]
        transverse=[k for k in range(3) if k!=j]
        inside &= (abs((cloud-c)@R[:,transverse])<=h[transverse]).all(axis=1)
    if hi<=lo:return None
    region=inside & (along>=lo) & (along<=hi)
    return dict(inner_faces_world_m=[(a[0]+t*axis).tolist() for t in (lo,hi)],
                gap_m=float(hi-lo),visible_samples=int(region.sum()),
                limits='Between tip AABB inner faces at planned pose. Nonzero does not prove grasp or identity; zero may mean occlusion. Finger bodies can also contact.')
