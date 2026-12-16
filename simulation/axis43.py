"""Post-hoc direction diagnostic. No privileged observation."""
import numpy as np
from limits13 import bounds
def orthogonal(original,s,stats):
    def inner(points,opening,**kw):
        center,z,base=original(points,opening,**kw)
        if kw:return center,z,[]
        surf=float(s.data['surface'])
        low,_=bounds(float(s.data['base_z']),surf)
        contact=max(low,z-min(.025,.5*(z-surf)))
        upper=points[points[:,2]>contact,:2]
        result=[]
        for v in base:
            a=v['axis'];axis=np.array([-a[1],a[0]])
            delta=upper-v['xy'];band=delta[abs(delta@a)<.012]
            width=float(2*max(abs(delta@axis)))
            valid=len(band)>=20 and .008<width<opening-.005
            stats.append(dict(points=len(band),width=width,valid=valid))
            if valid:result.append(dict(v,axis=axis,width=width,kind='orthogonal'))
        return center,z,result
    return inner
