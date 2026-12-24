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
# Same controlled task/body; only requested reasoning profile differs.
FAST_CASES=dict(zip(('R05D014','R05D015','R05D016','R05D017','R05D018','R05D019'),
                   [('cue','serial'),('cue','live'),('other','live'),('other','serial'),
                    ('same','serial'),('same','live')]))

READY_FAST_CASES=dict(zip(('R05D020','R05D021','R05D022','R05D023','R05D024','R05D025'),FAST_CASES.values()))

TASK=CUE_TASK.split('Propose one')[0].strip().replace(
    'as the signal.', 'as the signal. Use its colour at step 20 of the ongoing pick. '
    'Earlier or later colours need not represent that instant.')


# First two schedule-matched contrasts; reverse order for the negative control.
RECEIPT_CASES={f'R05D{i:03}':row for i,row in enumerate((
    ('cue','live',False),('cue','live',True),
    ('other','live',True),('other','live',False),
    ('cue','serial',True),('other','serial',True),
    ('same','live',True),('same','serial',True)),50)}


REPAIRED_CASES=dict(zip((f'R05D{i:03}' for i in range(58,66)),RECEIPT_CASES.values(),strict=True))


# Same six native arms as D059/60/62/63/64/65. Low throughout.
LOW_NATIVE=dict(zip((f'R05D{i:03}' for i in range(74,80)),
                    (row for row in REPAIRED_CASES.values() if row[2]),strict=True))


REVISION = dict(zip(('R05B170','R05B171','R05B172','R05B173'),
                    [('cue','live'),('other','serial'),('other','live'),('cue','serial')], strict=True))

REVISION.update(zip(("R05B174","R05B175","R05B176","R05B177"),reversed(list(REVISION.values())),strict=True))

def main(tag):
    native=False
    if tag in REVISION:
        condition,mode=REVISION[tag]
    elif tag in (RECEIPT_CASES|REPAIRED_CASES|LOW_NATIVE):
        condition,mode,native=(RECEIPT_CASES|REPAIRED_CASES|LOW_NATIVE)[tag]
    else:
        condition,mode=(CASES|FAST_CASES|READY_FAST_CASES)[tag]
    reasoning_effort='none' if tag in (FAST_CASES|READY_FAST_CASES|RECEIPT_CASES|REPAIRED_CASES) else 'low'
    pins()
    load('ES10')
    with Path('runs','g-attempt-'+tag).open('x') as f:
        json.dump(dict(code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            condition=condition,mode=mode,task=CUE_TASK if tag in REVISION else TASK,prefix='ES10',source='controlled successor',
            reasoning_effort=reasoning_effort,native_read=native),f)

    class Body(Live):
        worker_flags=('--r04-'+condition,)
    b=Body(config('E02',paced=True))
    print(b.run,flush=True)
    try:
        s=DuplexSession(b,'conditional')
        try:
            s.event('signal_protocol',source='fixed ES10 pick; voluntary successor only')
            if tag in REVISION:
                from r04_duplex import trial as propose_twice
                propose_twice(s,mode,clear=True)
                return
            trial(s,mode,TASK,native_read=native,engine_room=True,reasoning_effort=reasoning_effort)
        finally:
            s.close()
    finally:
        b.close()


if __name__=='__main__':
    main(sys.argv[1])
