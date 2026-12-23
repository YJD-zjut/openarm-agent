"""Native existing planner/query parity, with explicitly synthetic scope states."""
import copy
import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from rua_r05m.evidence import EvidenceView
from rua_r05m.guard_feedback import GuardFeedback, planning_scope
from rua_r05m.views_trial import ResearchViews


def main():
    rows = []
    for key in ('R05N01', 'R05N02'):
        task = ResearchViews(key, semantic_port=19146)
        cfg, _, _, _ = task.setup()
        sim = task.sim_class(cfg)
        task.started(sim)
        try:
            sim.get_robot_snapshot()
            before = dict(time=float(sim.d.time), qpos=sim.d.qpos.copy(),
                qvel=sim.d.qvel.copy(), ctrl=sim.d.ctrl.copy(), ops=copy.deepcopy(sim.ops),
                snap=sim.snap, lock=sim.locked, allowed=sim.planner.allowed,
                payload=sim.planner.payload, support=sim.planner.support)
            args = dict(action='move_relative', frame='base', translation_m=[0.,0.,0.],
                rotation_vector_rad=[0.,0.,0.], snapshot_id=sim.snap,
                assessment=dict(holding_state='empty', reason='read-only parity diagnostic'))
            baseline = EvidenceView('ordinary').call(sim, 'check_motion', args, None)
            revised = GuardFeedback('ordinary').call(sim, 'check_motion', args, None)
            scope = revised.pop('collision_scope')
            assert revised == baseline
            assert scope['run_id'] == sim.run.name and scope['sim_s'] == sim.d.time
            assert scope['operation_number'] == 0 and scope['rigid_registered_payload_included'] is False
            assert scope['physical_carrying'] is scope['dispatch_authorization'] is None
            for name in ('qpos', 'qvel', 'ctrl'):
                assert np.array_equal(before[name], getattr(sim.d, name))
            assert (before['time'],before['ops'],before['snap'],before['lock'],before['allowed'],before['payload'],before['support']) == (float(sim.d.time),sim.ops,sim.snap,sim.locked,sim.planner.allowed,sim.planner.payload,sim.planner.support)
            rows.append(dict(fixture=key, run=sim.run.name, initialization_sim_s=before['time'],
                original_result=baseline, added_scope=scope, state_unchanged=True))
        finally:
            sim.close()
    # These are scope-serialization counterexamples, NOT physically held objects.
    synthetic = []
    for registered in (False, True):
        for support in (False, True):
            fixture = SimpleNamespace(run=Path('synthetic-not-native'), d=SimpleNamespace(time=3.),
                ops=[None], planner=SimpleNamespace(payload=(18, 'synthetic-transform') if registered else None, support=support))
            scope = planning_scope(fixture)
            assert scope['rigid_registered_payload_included'] is registered
            assert scope['support_contact_mode'] is support
            assert scope['physical_carrying'] is scope['observed_payload_geometry_complete'] is None
            synthetic.append(dict(registered=registered,support=support,carrying=scope['physical_carrying']))
    old, new = EvidenceView('ordinary'), GuardFeedback('ordinary')
    a, b = old.setup(), new.setup()
    assert a[0] == b[0] and a[2:] == b[2:] and b[1][:-1] == a[1]
    out = dict(contributor='Monitor', native=rows, synthetic_scope_only=synthetic,
        original_model_planner_controller_guard_task_budget_unchanged=True,
        model_calls=0, task_actions=0,
        scope='Two original native fixture initializations then existing check_motion queries. '
              'Actual baseline return preserved with additive factual planner scope; no task movement. '
              'Registered payload cases only synthetic formatting, not loaded planning, reliable grip, '
              'whole-world perception, Panda migration, autonomous benefit or common-branch adoption.')
    Path(os.environ['R04_OUTPUT'], 'audit.json').write_text(json.dumps(out, indent=2))
    print('two native original query results preserved; explicit collision scope and four synthetic unknowns verified')


if __name__ == '__main__':
    main()
