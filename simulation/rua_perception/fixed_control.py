"""Developer comparison only. Never supplies a task sequence to the model."""
from rua_perception.physical import Episode, Sensors, put
from evaluate import evaluate
import subprocess
from pathlib import Path


def control(case):
    cfg,_,_,_=Episode(case).setup()
    sim=Sensors(cfg)
    status='unstarted'
    try:
        put(sim.run/'registration.json',dict(code=subprocess.check_output(
            ['git','rev-parse','HEAD'],cwd=Path(__file__).parent,text=True).strip(),
            source='fixed control, no LLM, one call per stage, no retries',
            scoring='evaluate.py placed for S09, red_lift_hold otherwise'))
        sim.get_robot_snapshot()
        preview=sim.prepare_grasp_preview()
        op=sim.dispatch('execute_grasp_attempt',preview_id=preview['preview_id'])
        status=op['status']
        if status=='completed':
            sim.get_robot_snapshot()
            if case=='S09':
                op=sim.dispatch('place_on_support',x_m=cfg['zone'][0],y_m=cfg['zone'][1],
                                snapshot_id=sim.snap,after_operation=len(sim.ops))
                status=op['status']
    except Exception as exc:
        status=repr(exc)
    finally:
        sim.close()
        put(sim.run/'fixed_status.json',dict(status=status))
    print(case,sim.run.name,status,evaluate(sim.run),flush=True)


if __name__=='__main__':
    for key in ('S01','S04','S09'):
        control(key)
