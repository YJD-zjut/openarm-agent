"""Repeat the H11 independent frozen native checks, then challenge H13 frames."""
from pathlib import Path
from unittest.mock import patch
import json,io,contextlib,runpy
import numpy as np
import mujoco as mj
from scipy.spatial.transform import Rotation
from rua_r05m.guard_feedback import GuardFeedback
from rua_r05m.evidence import EvidenceView
with contextlib.redirect_stdout(io.StringIO()):
    ctx=runpy.run_path(str(Path(__file__).parents[1]/'I01-H11/check.py'))
s=ctx['sim']
rows=[]
with patch.object(mj,'mj_step',side_effect=AssertionError('no physics')),\
     patch('socket.socket.connect',side_effect=AssertionError('no network')),\
     patch.object(s,'act',create=True,side_effect=AssertionError('no action')):
    tcp=s.d.body('openarm_right_hand_tcp')
    state=lambda:[x.copy() for x in (s.d.qpos,s.d.qvel,s.d.ctrl,tcp.xpos,tcp.xquat)]
    before=state()
    for frame in ['base','tcp']:
        offset=[23.,-17.,95.]
        a=dict(ctx['base'],translation_m=offset,frame=frame)
        expected=offset if frame=='base' else Rotation.from_quat(np.roll(tcp.xquat,-1)).apply(offset)
        for snap in ('unknown','another'):
            args=dict(a,snapshot_id=snap)
            try:EvidenceView('ordinary').call(s,'check_motion',args,None)
            except ValueError as error:assert str(error)=='ik_unreachable'
            else:raise AssertionError('negative control')
            r=GuardFeedback('ordinary').call(s,'check_motion',args,None)
            assert r['error']=='ik_unreachable'
            scope=r['query_failure_scope']
            g=scope['request_geometry']
            assert g['executed'] is False and scope['dispatch_authorization'] is None
            assert scope['collision_path_checked'] is False
            assert np.array_equal(g['tcp_base_m'],before[3])
            values=[g['nominal_base']['delta_'+k] for k in 'xyz']
            assert np.allclose(values,expected,atol=1e-12,rtol=0)
            assert all(np.array_equal(x,y) for x,y in zip(before,state()))
            assert s.d.time==0 and not s.ops and not s.locked and s.snap is None
            rows.append(dict(frame=frame,id=snap,geometry=g))
    assert not np.allclose(values,offset)
    print(json.dumps(rows,indent=2))
