"""Exercise the real OpenArm reference check with no physical dispatch."""
from unittest.mock import patch
from rua_g2.body import Bound, Instrumented
from types import SimpleNamespace
import numpy as np

body = object.__new__(Bound)
body.ops = []
body.plans = {'valid': ('s', 0, None, None), 'old': ('prev', 0, None, None),
              'bad': ('s', False, None, None), 'short': ()}
body.snap = 's'


body.d = SimpleNamespace(time=0.45, qpos=np.zeros(18))
body.stamp = body.snap
body.scene_state = (body.d.time, body.d.qpos.tobytes(), 0)


def call(key, sid='s'):
    return body.dispatch('execute_pose', snapshot_id=sid, plan_id=key,
                         holding_state='empty', after_operation=0)


with patch.object(
        Instrumented, 'dispatch', return_value={'sentinel': True}) as downstream:
    for key, reason in [('plan_0', 'not_in_current_registry'),
                        ('bad', 'invalid_record'), ('short', 'invalid_record')]:
        reply = call(key)
        assert reply == dict(dispatched=False, error='stale_plan',
                             plan_reference=reason, snapshot_current_at_check=True)
        print(key, reply)
    assert call('plan_0', 'prev') == dict(dispatched=False, error='stale_snapshot')
    downstream.assert_not_called()
    for key in ('valid', 'old'):
        assert call(key) == {'sentinel': True}
        downstream.assert_called_once_with('execute_pose', plan_id=key,
                                           holding_state='empty', after_operation=0)
        downstream.reset_mock()
    assert not body.ops
    print('snapshot precedence and downstream delegation preserved; no execution tested')
