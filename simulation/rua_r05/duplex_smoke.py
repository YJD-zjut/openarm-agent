"""Developer-controlled in-motion acquisition/review timing, not autonomous action."""
import argparse,json,subprocess
from pathlib import Path
from r03f_open import pins,config
from r03re_probe import Continuous
from r03re_window import SENSOR
from rua_r05.duplex import DuplexSession

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--id',required=True)
    a=p.parse_args()
    if not a.id.startswith('R05D') or not a.id.isalnum():
        p.error('new R05D identity required')
    pins()
    with (Path('runs')/('g-attempt-'+a.id)).open('x') as f:
        json.dump(dict(source='developer controlled',code=subprocess.check_output(
            ['git','rev-parse','HEAD'],text=True).strip(),
            purpose='actual acquisition and inference timing, not autonomous choice'),f)
    class SensorBody(Continuous):
        worker_flags=(SENSOR,)
    b=SensorBody(config('R04F',paced=True))
    print(b.run,flush=True)
    try:
        s=DuplexSession(b,'conditional')
        try:
            s.source='deterministic'
            r=s.actor('schedule','schedule_review',dict(
                question='Describe which coloured objects you can see and whether the hand appears to hold an object. State visual uncertainty.'))
            s.event('diagnostic_schedule',result=r)
            r=s.actor('hold','maintain_pose',dict(reference='current_state',steps=54))
            s.event('diagnostic_hold_return',result=r)
            print(json.dumps(dict(hold_status=r['status'],review_catalogue=s.actor('catalogue','read_review',{}))),flush=True)
            # Retain the actual late result; no second action is dispatched.
            for ref,future in s.review_jobs.items():
                result=future.result()
                print(json.dumps(dict(reference=ref,result=result)),flush=True)
        finally:s.close()
    finally:b.close()

if __name__=='__main__':main()
