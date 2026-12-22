"""Exercise a real observation exception without issuing robot action requests."""
import json
import os
from pathlib import Path
import numpy as np
from rua_r05m.new_task import NewTask
from rua_r05m.evidence import EvidenceView
from rua_r05m.guard_feedback import GuardFeedback


def main():
    fixture = NewTask()
    cfg, _, _, _ = fixture.setup()
    sim = fixture.sim_class(cfg)
    fixture.started(sim)
    try:
        sim.get_robot_snapshot()
        before = (float(sim.d.time), sim.d.qpos.copy(), sim.d.ctrl.copy(),
                  len(sim.ops), sim.snap, sim.locked)
        args = dict(snapshot_id='independent-invalid-reference', camera='d415',
                    index=0, closing_base=[0, 1, 0], depth_below_top_m=0.01)
        try:
            EvidenceView('ordinary').call(sim, 'measure_grasp_axes', args, None)
        except ValueError as exc:
            original = str(exc)[:220]
        else:
            raise AssertionError('Original actual handler did not reject the stale reference')
        result = GuardFeedback('ordinary').call(sim, 'measure_grasp_axes', args, None)
        assert original == result['error'] == 'stale snapshot'
        assert 'dispatched' not in result and 'status' not in result
        feedback = result['execution_guard_state']
        assert feedback['run_id'] == sim.run.name
        assert feedback['sim_s'] == float(sim.d.time)
        assert feedback['operation_number'] == len(sim.ops)
        assert feedback['observation']['snapshot_id'] == sim.snap
        assert feedback['physical_effect'] == dict(carrying=None, object_identity=None, task_complete=None)
        assert before[0] == sim.d.time
        assert np.array_equal(before[1], sim.d.qpos)
        assert np.array_equal(before[2], sim.d.ctrl)
        assert before[3:] == (len(sim.ops), sim.snap, sim.locked)
        out = dict(run_id=sim.run.name, actual_original_exception=original,
                   candidate_result=result, action_requests=0, model_requests=0,
                   unchanged_time_qpos_ctrl_operations_snapshot_lock=True,
                   scope='Native initialization450 substeps only; no additional physical integration, action, loaded-state or model-benefit claim.')
        Path(os.environ['R04_OUTPUT'], 'native.json').write_text(json.dumps(out, indent=2))
        print(json.dumps(dict(run_id=sim.run.name, actual_error=original,
                             read_exception_feedback_verified=True, action_requests=0)), flush=True)
    finally:
        sim.close()


if __name__ == '__main__':
    main()
