"""Compare original and candidate preview with recorded seeds on offline qpos copies."""
import json
import os
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
from unittest import TestCase
import numpy as np
import mujoco as mj
from model import make,pose
from plan import Planner,fk
from .projected_pairs import ExplainedBody,SimpleBody,summarize,role

out=Path(os.environ['R04_OUTPUT'])
p=Path('runs/10ec075228e94869945ef27d5b4ecd37')
def read(name):
    return json.loads((p/name).read_bytes())

witness=json.loads((out.parent/'M05-R06TWO1/result.json').read_bytes())
calls=[r for r in witness['records'] if r['tool']=='prepare_grasp_preview']
sids=[e['args']['snapshot_id'] for e in calls]
original=read('candidates.json')
assert [len([x for x in original if x['snapshot_id']==sid])for sid in sids]==[51,64]
checks=TestCase()


def trial(op,body):
    source=calls[op]
    sid=sids[op]
    expected=[r for r in original if r['snapshot_id']==sid]
    b=body.__new__(body)
    b.cfg=read('config.json')
    b.m=make(b.cfg)
    b.d=mj.MjData(b.m)
    b.ops=read('operations.json')[:source['op']]
    edge=(b.ops[-1]['actual_after'] if b.ops else read('operations.json')[0]['actual_before'])
    b.d.time=edge['sim_time']
    with np.load(p/'physics.npz',allow_pickle=False) as physics:
        t=physics['time'].reshape(-1)
        i=np.flatnonzero(t<=b.d.time+1e-9)[-1]
        b.d.qpos[:]=physics['qpos'][i]
    b.d.qpos[:18]=edge['joint_state']['position']
    mj.mj_forward(b.m,b.d)
    np.testing.assert_allclose(fk(b.d)[:3,3],read(sid+'.body.json')['measurement']['tcp_m'],rtol=0,atol=1e-9)
    c=b.d.camera('d435')
    b.frames={'d435':(None,None,pose(c.xpos,c.xmat.reshape(3,3)@np.diag([1,-1,-1])))}
    b.views=read(sid+'.surfaces.json')
    b.planner=Planner(b.m)
    b.snap=b.stamp=sid
    b.scene_state=(b.d.time,b.d.qpos.tobytes(),len(b.ops))
    # Simulate an earlier search under another snapshot. No real authority.
    old=deepcopy([r for r in original if r['snapshot_id']!=sid])
    b.candidates=list(old)
    b.plans={'prior':('preserve',)}
    b.view_plans={}
    b.previews={}
    seeds=iter(np.array(x['seed'])for i,x in enumerate(expected)
               if i and expected[i-1]['yaw_deg']==x['yaw_deg'])
    b.search_rng=SimpleNamespace(uniform=lambda *args:next(seeds))
    with checks.assertRaisesRegex(ValueError,'stale_snapshot'):
        b.preview(**dict(source['args'],snapshot_id=sids[1-op]))
    assert b.candidates==old
    result=b.preview(**source['args'])
    assert next(seeds,None) is None and b.plans['prior']==('preserve',)
    assert not b.planner.allowed and not b.planner.payload and not b.planner.support
    b.current(sid)
    assert len(b.ops)==source['op'] and b.d.time==source['time']
    assert b.candidates[:len(old)]==old
    new=b.candidates[len(old):]
    assert len(new)==len(expected)
    for generated,saved in zip(new,expected):
        for field in ('stage','yaw_deg','snapshot_id'):
            assert generated[field]==saved[field]
        np.testing.assert_array_equal(generated['seed'],saved['seed'])
        if saved['stage']=='collision':
            assert len(generated['rejected'])==len(saved['rejected'])
            for a,v in zip(generated['rejected'],saved['rejected']):
                assert list(a[:2])==v[:2]
                np.testing.assert_allclose(a[2],v[2],rtol=0,atol=1e-9)
    if not op:
        row,=result['options']
        assert row.pop('preview_id') in b.plans
        original_row=deepcopy(source['response']['options'][0])
        original_row.pop('preview_id')
        assert row==original_row
    else:
        assert list(b.plans)==['prior']
    return result

evidence={}
for i in (1,0):
    old=trial(i,SimpleBody)
    new=trial(i,ExplainedBody)
    assert {k:v for k,v in new.items() if k!='predicted_interference'}==old
    if i==0:
        assert old==new
    else:
        pairs=new['predicted_interference']['first_predicted_pairs']
        assert sum(row['attempts'] for row in pairs)==new['checked']['collision']==9
        assert new['checked']['contact_ik']==55
    print(i,new.get('checked'),new.get('predicted_interference'),flush=True)
    evidence[sids[i]]=new

sid=sids[1]
r=dict(snapshot_id=sid,stage='collision',rejected=[('bracket','block15',-.001)])
assert role('block15')=='scene_geometry' and role('openarm_left_private_target')=='unknown'
assert 'block15' not in json.dumps(summarize([r],sid))
assert 'reward' not in json.dumps(summarize([dict(r,rejected=[('reward','bracket',0.)])],sid))
for seq in ([],[dict(r,snapshot_id=sids[0]),r],[dict(r,rejected=[])],[dict(r,stage='clear')],
            [dict(r,stage='contact_ik')],[dict(r,rejected=[('a','b',float('nan'))])]):
    assert summarize(seq,sid) is None
assert summarize([dict(r,stage='approach_ik',rejected='ik')],sid)['first_predicted_pairs']==[]
(out/'proof.json').write_text(json.dumps(evidence,indent=2,allow_nan=False))
print('old and new preview agree, scope and redaction controls passed')
