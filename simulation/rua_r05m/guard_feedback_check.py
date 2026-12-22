"""Native initialized body integration check: reads only after initialization."""
import json
import os
from pathlib import Path
import numpy as np
from rua_r05m.new_task import NewTask
from rua_r05m.guard_feedback import GuardFeedback,execution_state


def main():
    fixture=NewTask()
    cfg,_,_,_=fixture.setup()
    sim=fixture.sim_class(cfg)
    fixture.started(sim)
    print('native-feedback-read-check',sim.run.name,flush=True)
    try:
        sim.get_robot_snapshot()
        before=(float(sim.d.time),sim.d.qpos.copy(),sim.d.ctrl.copy(),len(sim.ops),sim.snap)
        result=execution_state(sim)
        assert result['observation']['fresh'] is True
        assert result['body_measurement']['run_id']==sim.run.name
        assert result['body_measurement']['joint_state']==sim.get_robot_state()['joint_state']
        assert result['guard']['collision_payload_registered'] is False
        assert not result['current_placement_gate']['native_precondition_conjunction']
        policy=GuardFeedback('ordinary')
        locked=sim.locked
        sim.locked=True
        try:
            locked_read=policy.call(sim,'execution_state',{},None)
            assert locked_read['guard']['locked'] and sim.locked
        finally:
            sim.locked=locked
        assert before[0]==sim.d.time and before[3:]==(len(sim.ops),sim.snap)
        assert np.array_equal(before[1],sim.d.qpos) and np.array_equal(before[2],sim.d.ctrl)
        result['verification']=dict(original_initialized_body=True,new_action_requests=0,
            time_and_qpos_ctrl_unchanged_by_queries=True,locked_read_does_not_clear_lock=True,
            scope='Only native initialization450 substeps; no loaded/contact success or policy-benefit evidence.')
        Path(os.environ['R04_OUTPUT'],'native.json').write_text(json.dumps(result,indent=2))
        print('native identity/current body/guard join verified, no action or time advance from reads')
    finally:
        sim.close()


if __name__=='__main__':main()
