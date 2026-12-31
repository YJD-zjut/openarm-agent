"""Non-dispatch tests. Pair with the independent dense baseline on E2."""
import json
import os
from pathlib import Path
import sys
import time

import numpy as np
from scipy.spatial.transform import Rotation
from .free_sweep import closest, palm, default_body
from .predict_test import check


def brute():
    """Compare pruning to all face evaluations at arbitrary known transforms."""
    rng=np.random.default_rng(802)
    gid,planes,_=palm()
    r=float(default_body().geom_rbound[gid])
    cases=[]
    for i in range(7):
        t=np.arange(39)
        q=rng.uniform(-1,1,size=(len(t),3))*r
        rot=Rotation.random(len(q),random_state=rng).as_matrix()
        p=rng.normal(size=(120,3))*r*(1 if i<6 else 1e3)
        uv=np.c_[np.arange(len(p)),np.arange(len(p))]
        out=closest((q,rot,None),t,p,uv)
        minima=[]
        for c,R in zip(q,rot):
            local=(p-c)@R
            active=local[np.linalg.norm(local,axis=1)<=r]
            if len(active):
                minima.append(float((active@planes[:,:3].T+planes[:,3]).max(axis=1).min()))
        assert (not minima)==(out is None)
        assert out is None or abs(out['plane_margin_m']-min(minima))<1e-11
        cases.append(None if not minima else min(minima))
    return cases


if __name__=='__main__':
    actual=check(Path(sys.argv[1]))
    old=json.loads(Path(sys.argv[2]).read_bytes())
    for a,b in zip(actual['surface'],old['surface'],strict=True):
        assert a['counts']==b['counts']
        for key in ('reference','free_response'):
            x,y=a[key],b[key]
            if x is None or y is None:
                assert x is y
            else:
                assert x['pixel']==y['pixel']
                assert abs(x['plane_margin_m']-y['plane_margin_m'])<1e-11
    actual.update(reference_s=old['timing'],synthetic_signed_minima_m=brute())
    (Path(os.environ['R04_OUTPUT'])/'match.json').write_text(json.dumps(actual,indent=2))
    print(actual['timing'],actual['reference_s'],actual['synthetic_signed_minima_m'])
