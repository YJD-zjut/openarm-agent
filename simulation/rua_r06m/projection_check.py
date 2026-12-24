"""Isolated contract checks: no rendering, robot dispatch or physics advance."""
from types import SimpleNamespace
from unittest.mock import patch
import json
import numpy as np
from rua_r04b import visibility as v

body = object.__new__(v.ViewBody)
body.monitor = object()
body.cfg = {}
body.m = object()
body.d = SimpleNamespace(qpos=np.zeros(18))
body.views = {'d415': [object()]}
q = np.arange(7) / 10
body.plans = {'a': ('s', q)}
body.view_plans = {}
scratch = SimpleNamespace(qpos=np.zeros(18))
fake_mj = SimpleNamespace(MjData=lambda m: scratch, mj_forward=lambda m, d: None)
for extra, point, expected in [(False, [150, 30], 30.0), (True, [642, 40], -2.0),
                               (False, None, None), (True, [0, 80], 0.0)]:
    body.view_plans = {'a': -q} if extra else {}
    def project(item, pose):
        assert item is body.views['d415'][0]
        np.testing.assert_array_equal(pose, -q if extra else q)
        if point is None:
            raise ValueError('behind_camera')
        return np.asarray([point])
    body.projection = project
    base = dict(options=[dict(preview_id='a')], executed=False)
    with patch.object(v, 'mj', fake_mj), patch.object(v, 'fk', lambda d: d.qpos[9:16]), patch.object(
            v.Event, 'preview', return_value=base):
        result = body.preview('s', 'd415', 0, fit_wrist=extra)
    assert result['executed'] is False and len(result['options']) == 1
    row = result['options'][0]
    src = row['projection_source']
    assert src['input_camera'] == 'd415' and src['camera'] == 'd435'
    assert src['input_snapshot_id'] == 's' and src['input_surface_index'] == 0
    assert src['right_arm_q_rad'] == (-q if extra else q).tolist()
    assert (src['pose'] == 'extra_inspection') == extra
    assert row['projected_border_px'] == expected and row['preview_id'] == 'a'
    assert not body.cfg and not body.d.qpos.any()
    print(json.dumps(result, allow_nan=False))
