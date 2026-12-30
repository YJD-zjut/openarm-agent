"""Offline cross-checks on real saved exposures. No actor call or physics."""
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import numpy as np

from general09 import patches
from .predict_test import load_views
from .visible_change import pin, compare, compact, rays, residual
from .change_reader import applicable


def load_bundle(run, sid):
    op = json.loads((run/(sid+'.json')).read_bytes())['operation_number']
    frames = []
    for obs in load_views(run,sid):
        members=[]
        T = np.array(obs.view.source['T_base_camera'])
        visible = patches((obs.rgb,obs.view.depth,T),obs.identity.camera,members=members)
        sample = pin(run.name,op,obs,members)
        assert len(sample.regions)==len(visible)
        frames.append(sample)
    return tuple(frames)


def check(root):
    ops = json.loads((root/'operations.json').read_bytes())
    op = ops[0]
    s0,s1,s2 = op['observation_before'],op['alignment']['snapshot_id'],ops[1]['observation_before']
    a,b,c = [load_bundle(root,k) for k in (s0,s1,s2)]
    a1 = a[0]
    for x in [a1.T,a1.rgb,a1.depth,a1.K,a1.regions[0][1]]:
        try:
            x.setflags(write=True)
        except ValueError:
            pass
        else:
            raise AssertionError('mutable_data')
    data = compare(a,b)
    assert applicable(data,op,op,root.name)
    for kw in (dict(attempt_id='other'),dict(operation_number=2),dict(halted=True),
               dict(execution_unknown=True),dict(status='stopped')):
        assert not applicable(data,op,dict(op,**kw),root.name)
    assert not applicable(data,dict(op,alignment={'snapshot_id':s2}),op,root.name)
    assert not applicable(data,op,op,'unrelated')
    rev = 0
    for x,y in [(b,a),(a,a),(a,[replace(b[0],run='x')]),(a,[b[0],c[1]]),
                (a,[b[0],b[0]]),(b,[replace(c[0],operation=0)])]:
        try:
            compare(x,y)
        except ValueError:
            rev+=1
        else:
            raise AssertionError('unrelated_pair')
    assert rev==6
    # Compare the vectorized pixel convention against the original scalar
    # projector. No snapshot identity is forged to make two real states match.
    n=0
    for dst,obs in zip(b,load_views(root,s1),strict=True):
        for _,xyz,_ in a1.regions:
            scalar=obs.project_evidence(obs,xyz)['points']
            count,unique,ids,_,_,dz=rays(xyz,dst)
            assert count==sum(v['in_frame'] for v in scalar)
            assert np.allclose([scalar[i]['depth_minus_expected_m'] for i in ids],dz,atol=1e-10)
            n+=len(ids)
    assert n>0
    # Exact zero if one sensor is compared to its own projection. No-depth
    # and outside the frustum must not return geometric improvement.
    for reg in a1.regions:
        same=residual(reg,a1)
        assert same['valid']==reg[0] and np.allclose(same['dz_mm'],0)
        assert same['median_rgb_mae']==0
        for destination in (replace(a1,depth=np.zeros_like(a1.depth)),
                            replace(a1,depth=np.full_like(a1.depth,np.nan))):
            v=residual(reg,destination)
            assert not v['valid'] and 'dz_mm' not in v
        behind=reg[1]*0+a1.T[:3,3]-a1.T[:3,2]
        v=residual((reg[0],behind,reg[2]),a1)
        assert not v['projected'] and 'dz_mm' not in v
    return dict(run=root.name,matched_rays=n,internal=data,post=compare(a,c),
                negatives={'wrong_receipt':7,'bad_pairs':rev,'unmeasured_per_surface':3},
                unchanged_per_surface=True,immutable_copies=True)


if __name__=='__main__':
    result=check(Path(sys.argv[1]))
    Path(os.environ['R04_OUTPUT'],'controls.json').write_text(json.dumps(result,indent=2,allow_nan=False))
    print(result['matched_rays'],result['negatives'])
    for key in ('internal','post'):
        print(key,compact(result[key])['old_surfaces'])
