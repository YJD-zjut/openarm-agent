"""Offline A16 measured-state reconstruction; no controller or simulation steps."""
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import mujoco as mj
import numpy as np
from scipy.spatial.transform import Rotation
from backend import Sim
from model import make
from plan import Planner
from rua_r05m.guard_feedback import GuardFeedback
from rua_r05m.evidence import EvidenceView


def main(root):
    assert root.name=='4c51a835d1ab49c98b7a7f71f49f4da4'
    read=lambda name: json.loads((root/name).read_bytes())
    m=make(read('config.json'))
    # Only the native read-only solve path. No episode setup or payload reconstruction.
    sim=object.__new__(Sim)
    sim.m=m
    sim.run=root
    sim.ops=[]
    sim.cameras_by_id={}  # Review.call snapshots the existing catalog even for IK queries.
    sim.planner=Planner(m)
    policy=GuardFeedback('ordinary')
    rows=[]
    for c in read('events.json')['calls']:
        if c['tool']!='check_motion' or c['result'].get('error')!='ik_unreachable':
            continue
        i=c['i']
        call,=read(f'{i}.response.json')['choices'][0]['message']['tool_calls']
        assert call['id']==c['id']
        a=json.loads(call['function']['arguments'])
        body=read(a['snapshot_id']+'.body.json')['measurement']
        sim.d=d=mj.MjData(m)
        for name,v in zip(body['joints']['name'],body['joints']['position'],strict=True):
            d.qpos[m.joint(name).qposadr[0]]=v
        mj.mj_forward(m,d)
        before=d.qpos.copy()
        result=policy.call(sim,'check_motion',a,None)
        assert result['error']==c['result']['error']
        scope=result['query_failure_scope']
        assert scope['dispatch_authorization'] is None and scope['collision_path_checked'] is False
        geo=scope['request_geometry']
        assert geo['executed'] is False and 'feasible' not in result
        np.testing.assert_allclose(geo['tcp_base_m'],body['tcp_m'],atol=1e-12,rtol=0)
        v=np.asarray(a['translation_m'])
        if a['frame']=='tcp':
            v=Rotation.from_quat(body['quat_xyzw']).apply(v)
        reported=[geo['nominal_base']['delta_'+k] for k in 'xyz']
        np.testing.assert_allclose(reported,v,atol=1e-12,rtol=0)
        assert np.array_equal(d.qpos,before) and d.time==0 and not sim.ops
        rows.append(dict(turn=i,frame=a['frame'],snapshot=a['snapshot_id'],base_m=reported))
    assert len(rows)==91
    stale=policy.call(sim,'check_motion',dict(a,snapshot_id='other'),None)
    assert stale['query_failure_scope']==scope
    for error in ('planned collision','unclassified'):
        with patch.object(EvidenceView,'call',side_effect=ValueError(error)):
            check=policy.call(sim,'check_motion',a,None)['query_failure_scope']
            assert ('request_geometry' in check)==(error=='planned collision')
            assert check['dispatch_authorization'] is None
    data=dict(original=root.name,rows=rows,example=result['query_failure_scope'],
              stale_same=True,synthetic=['planned collision','unclassified'],
              scope='Measured joints only; no original payload, timing, or dynamics replay. No inferred benefit.')
    Path(os.environ['R04_OUTPUT'],'audit.json').write_text(json.dumps(data,indent=2))
    print('base/tcp',sum(r['frame']=='base' for r in rows),sum(r['frame']=='tcp' for r in rows))


if __name__=='__main__':
    main(Path(sys.argv[1]))
