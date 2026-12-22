"""R05-S02 controlled timing experiment; fixed grasp, voluntary model successor."""
import json
from pathlib import Path
import subprocess
import sys
from r04_duplex import Live, pins, config, CUE_TASK
from r04a_watch import trial
from r03e_prefix import load
from rua_r05.duplex import DuplexSession

# Order alternates within pairs. Never exposed to model.
CASES=dict(zip(('R05D008','R05D009','R05D010','R05D011','R05D012','R05D013'),
               [('cue','live'),('cue','serial'),('other','serial'),('other','live'),
                ('same','live'),('same','serial')]))
TASK=CUE_TASK.split('Propose one')[0].strip().replace(
    'as the signal.', 'as the signal. Use its colour at step 20 of the ongoing pick. '
    'Earlier or later colours need not represent that instant.')


def main(tag):
    condition,mode=CASES[tag]
    pins()
    load('ES10')
    with Path('runs','g-attempt-'+tag).open('x') as f:
        json.dump(dict(code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            condition=condition,mode=mode,task=TASK,prefix='ES10',source='controlled successor'),f)

    class Body(Live):
        worker_flags=('--r04-'+condition,)
    b=Body(config('E02',paced=True))
    print(b.run,flush=True)
    try:
        s=DuplexSession(b,'conditional')
        try:
            s.event('signal_protocol',source='fixed ES10 pick; voluntary successor only')
            trial(s,mode,TASK,engine_room=True)
        finally:
            s.close()
    finally:
        b.close()


if __name__=='__main__':
    main(sys.argv[1])
