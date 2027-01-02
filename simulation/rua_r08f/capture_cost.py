"""Closed A/B capture comparison under the exact registered F396 conditions."""
from io import BytesIO
from pathlib import Path
import json,os
import numpy as np
from .solve_capture import SolvePipe
from .idle_cost import Native,trial
from .timing_study import sealed


class External(Native):
    solve_recorder=SolvePipe


def compare(job,ref,raw,x,name):
    orig=ref['native']
    assert x['initial']==orig['initial'] and x['final']==orig['final']
    for key in ('solve','sweep'):
        assert x['traces'][key]['sha']==orig['traces'][key]['sha']
    with np.load(BytesIO(raw('original/samples.npz')),allow_pickle=False) as a:
        with np.load(job/name/'samples.npz',allow_pickle=False) as b:
            for k in ('time','qpos','qvel','ctrl','last'):
                assert np.array_equal(a[k],b[k]),k
    v=json.loads((job/name/'solve-capture.json').read_bytes())
    assert v['steps']==4000 and v['rows']==8000
    return dict(**x,capture=v,exact_control=True,clock_ratio=x['wall_s']/orig['wall_s'])


def run(job):
    ref,raw=sealed(396)
    result=[]
    for name in ('first','second'):
        x=trial(job,External,profile=False,name=name)
        with (job/name/'timing.json').open('x') as f:json.dump(x,f,allow_nan=False)
        result.append(compare(job,ref,raw,x,name))
    return dict(job=job.name,code=(job/'code').read_text().strip(),reference=ref['job'],
                cases=result,scope='Offline hold. Startup and drain included separately. No GPU or model.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF400'
    print(json.dumps(run(job),allow_nan=False,indent=1))
