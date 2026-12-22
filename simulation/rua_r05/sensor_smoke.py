"""Developer physical comparison, not an autonomous task."""
import argparse,json,subprocess
from pathlib import Path
from r03f_open import pins,config
from r03re_probe import Continuous
from r03re_window import SENSOR
from rua_r05.sensors import SensorSession


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--id',required=True)
    p.add_argument('--sensor',action='store_true')
    a=p.parse_args()
    if not a.id.isalnum() or not a.id.startswith('R05D'):
        p.error('new R05D identity required')
    pins()
    with (Path('runs')/('g-attempt-'+a.id)).open('x') as f:
        f.write(json.dumps(dict(
        source='deterministic diagnostic',sensor=a.sensor,
        code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip())))
    cls=Continuous
    if a.sensor:
        class SensorBody(Continuous):
            worker_flags=(SENSOR,)
        cls=SensorBody
    b=cls(config('R04F',paced=True))
    print(b.run,flush=True)
    try:
        s=SensorSession(b,'conditional')
        try:
            s.source='deterministic'
            r=s.actor('hold','maintain_pose',dict(reference='current_state',steps=10))
            print(json.dumps(dict(receipt=r,stream=s.actor('index','sensor_history',{}))),flush=True)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':main()
