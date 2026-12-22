"""R05-S02. Controlled ES10 prefix only, not an autonomous pick."""
import json
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen

from r03e_prefix import load
from r04b_live import Trial, Live, TASK, pins, config, trial
from rua_r05.duplex import DuplexSession

CASES = dict(zip((f'R05D{i:03}' for i in range(26,34)), (
    ('edge','live'), ('edge','serial'),
    ('distractor','serial'), ('distractor','live'),
    ('stable','live'), ('stable','serial'),
    ('late','serial'), ('late','live')),strict=True))


COMPLETE_CASES=dict(zip((f"R05D{i:03}" for i in range(42,50)), CASES.values(), strict=True))

class Matched(Trial, DuplexSession):
    """R04 scoped watch command over R05 session. No actuator in inference thread."""


def main(tag):
    condition, mode = (CASES | COMPLETE_CASES)[tag]
    pins()
    load('ES10')
    with urlopen('http://127.0.0.1:11439/v1/models',timeout=5) as r:
        models = json.load(r)['data']
    if not any(m['id']=='qwen4' and m['status']['value']=='loaded' and
               m['meta']['n_ctx']==32768 for m in models):
        raise RuntimeError('unverified local service')
    with Path('runs','g-attempt-'+tag).open('x') as f:
        json.dump(dict(code=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
                       task=TASK,mode=mode,condition=condition,prefix='ES10',matched_watch=True,
                       model='qwen4',effort='low',source='controlled successor'),f)

    class Body(Live):
        worker_flags=('--r04-'+condition,)
    b=Body(config('E02',paced=True))
    print(b.run,flush=True)
    try:
        s=Matched(b,'conditional')
        try:
            s.event('matched_watch',tag=tag,model_selects_watch=True,source='ES10 fixed pick')
            trial(s,mode,False,feedback=True,matched_watch=True)
        finally:
            s.close()
    finally:
        b.close()


if __name__=='__main__':
    tag,=sys.argv[1:]
    main(tag)
