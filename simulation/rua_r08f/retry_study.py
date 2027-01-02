"""Frozen transport rejections. Never issue a new command."""
from pathlib import Path
import os,json
from .place_study import study
from rua_r08m.foundation.upstream import library


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF359'
    library()
    cases=[]
    for tag in ('351','352','357','358'):
        trial=study(tag,retry_only=True)
        trial.update(tag=tag)
        (job/(tag+'.json')).write_text(json.dumps(trial,indent=1,allow_nan=False))
        cases.append(trial)
    print(json.dumps(dict(code=(job/'code').read_text().strip(),job=job.name,runs=cases,
                     model_calls=0,scope='Identical requested XY, frozen adjacent latch samples. '
                     'Motion and release outcomes untested.'),indent=1,allow_nan=False))
