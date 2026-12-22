"""Developer empty-hand stationary control, no model or grasp command."""
import json
import os
from pathlib import Path
from rua_r05m.new_task import NewTask


def main():
    policy=NewTask('R05N02')
    cfg,_,_,_=policy.setup()
    sim=policy.sim_class(cfg)
    policy.started(sim)
    print('stationary-world-diagnostic',sim.run.name,flush=True)
    before=sim.get_robot_state()
    try:
        # Match D04's actual end time, not a new Agent action budget.
        sim.step(23614)
    finally:
        result=dict(run=sim.run.name,developer_control='original initial joint controls unchanged',
                    matched_reference='8f8278ca12874dd5a8076c9ed911db3c end24.064s',
                    model_calls=0,actions=len(sim.ops),before=before,after=sim.get_robot_state(),locked=sim.locked)
        Path(os.environ['R04_OUTPUT'],'result.json').write_text(json.dumps(result,indent=2))
        sim.close()


if __name__=='__main__':main()
