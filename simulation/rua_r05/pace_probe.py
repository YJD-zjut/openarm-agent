"""Panda empty-hand timing control, no autonomous decisions or policy inputs."""
import json
import subprocess
import sys
import time
from pathlib import Path
from r03f_open import pins, config
from r03re_probe import Continuous
from r03re_window import SENSOR
from rua_r05.sensors import SensorSession


class Body(Continuous):
    worker_flags=(SENSOR,)


def main(tag):
    if not tag.startswith('R05D') or not tag.isalnum():
        raise ValueError('developer diagnostic only')
    pins()
    with Path('runs','g-attempt-'+tag).open('x') as f:
        json.dump(dict(code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                       source='developer deterministic',pause_s=1),f)
    arm=Body(config('R04F',paced=True))
    print(arm.run,flush=True)
    try:
        s=SensorSession(arm,'conditional')
        try:
            s.source='deterministic'
            for i in (1,2):
                if i==2:
                    time.sleep(1)
                a=s.actor('probe'+str(i),'maintain_pose',dict(reference='current_state',steps=10))
                print(json.dumps(a),flush=True)
                if a['status']!='motion_completed' or s.unknown or s.current()['locked']:
                    raise RuntimeError('unconfirmed hold or protection')
        finally:
            s.close()
    finally:
        arm.close()


if __name__=='__main__':
    main(sys.argv[1])
