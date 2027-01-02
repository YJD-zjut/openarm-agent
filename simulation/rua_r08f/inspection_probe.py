"""F308. The exact chosen, solved pose, not an alternate seed bank or a live writer."""
from copy import deepcopy
import json
import numpy as np
from rua_r08m.foundation.native import query_state
from .inspection import offer
from .cropped_pair import study


def exercise(b,header,ask,target,row,u,q,center):
    source=ask['snapshot_id'],ask['view'],ask['index']
    assert source[1:] == ('d415',0) and b.snap==source[0]
    k=row['preview_id']
    # Only form a scratch copy of the *known* solved preview. A marker of
    # the old instance cannot be issued in a real scene, even by mistake.
    b.d.time=header['sim_time']
    b.d.ctrl[15]=b.m.actuator_ctrlrange[15,1]
    b.locked=False
    b.ops=[None]*header['operation_number']
    b.previews={k:source}
    b.views={'d415':[target]}
    b.plans[k]=(b.snap,u,q,center)
    b.review=None
    from rua_g2.body import Bound
    b.stamp=b.snap
    b.scene_state=(b.d.time,b.d.qpos.tobytes(),len(b.ops))
    b.current=lambda x:Bound.current(b,x)
    state=query_state(b)
    original=dict(options=[row],executed=False)
    before=deepcopy(original)
    v=offer(b,original,source)
    base,new=v['options']
    key=new['preview_id']
    assert original==before and base==row and not v['executed'] and new['inspection_for']==k
    assert query_state(b)==state and b.previews[key]==source and k!=key and k not in b.view_plans
    assert all(np.array_equal(x,y) for x,y in zip(b.plans[k],b.plans[key],strict=True))
    assert new['extra_inspection_move'] and new['projected_border_px']>0
    assert new['yaw_deg']==base['yaw_deg'] and new['nominal_transport']==base['nominal_transport']
    assert not b.planner.check(b.d,[u,b.view_plans[key],q,u])
    return dict(base=base,inspection=new,view_q=b.view_plans[key].tolist(),physical_state_unchanged=True)


if __name__=='__main__':
    assert __debug__
    print(json.dumps(study(check_preview=exercise),indent=1,allow_nan=False))
