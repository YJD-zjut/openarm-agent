"""Endpoint-only counterexample search. No continuation, primitive or simulator."""
import json
from pathlib import Path
import sys
import os
from time import perf_counter

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

from plan import Planner, fk, mj
from .effects import read
from .free_sweep import default_body


def contrast(item):
    m=default_body()
    planner=Planner(m)
    d=planner.test
    lo,hi=m.jnt_range[9:16].T
    seed=np.asarray(item['seeds'][0]['seed_rad'])
    seeds=[seed,*np.random.default_rng(3).uniform(lo,hi,(23,7))]
    T=np.array(item['goal'])
    d.qpos[9:16]=seed
    mj.mj_forward(m,d)
    axes=dict(origin=d.xanchor[9:16].tolist(),unit=d.xaxis[9:16].tolist(),
              q0=seed.tolist(),bounds=[lo.tolist(),hi.tolist()])
    def residual(q):
        d.qpos[9:16]=q
        mj.mj_kinematics(m,d)
        A=fk(d)
        return np.r_[A[:3,3]-T[:3,3],.16*Rotation.from_matrix(A[:3,:3]@T[:3,:3].T).as_rotvec()]
    output=[]
    for full,method in [(True,'dogbox'),(True,'trf'),(False,'dogbox')]:
        def task(q):
            return residual(q) if full else residual(q)[:3]
        results=[]
        before=perf_counter()
        for i,q0 in enumerate(seeds):
            sol=least_squares(task,np.clip(q0,lo,hi),bounds=(lo,hi),method=method,max_nfev=90,gtol=2e-9)
            q=sol.x
            err=residual(q)
            val=float(np.linalg.norm(sol.fun))
            if full and method=='dogbox' and (val<.0001 or i==0):
                check=planner.ik(T,q0)
                assert (check is not None)==(val<.0001)
                if check is not None:
                    assert np.allclose(q,check)
            results.append(dict(i=i,q=q.tolist(),q0=q0.tolist(),n=sol.nfev,loss=val,
                               reached=val<.0001,limits=sol.active_mask.tolist(),
                               position_mm=float(np.linalg.norm(err[:3])*1000),
                               rotation_rad=float(np.linalg.norm(err[3:])/.16)))
        output.append(dict(method=method,full=full,count=len(results),
                        passed=sum(x['reached'] for x in results),best=min(results,key=lambda r:r['loss']),
                        seconds=perf_counter()-before,results=results))
    return dict(op=item['op'],geometry=axes,target=T.tolist(),trials=output)


if __name__=='__main__':
    old=read(Path(sys.argv[1]))
    result=dict(run=old['run'],through=old['through'],data=[contrast(x) for x in old['targets']],
            limitation='Cartesian position-only changes the actor orientation contract. No permission. Endpoint-only, no path or physical claim.')
    Path(os.environ['R04_OUTPUT'],'contrast.json').write_text(json.dumps(result,allow_nan=False,indent=2))
    for r in result['data']:
        print([(x['method'],x['full'],x['passed'],round(x['best']['loss'],6)) for x in r['trials']])
