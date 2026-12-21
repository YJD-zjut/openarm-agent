"""Read only the registered V02 archive. A controller cannot import evaluation labels here."""
from collections import Counter
import json
import os
from pathlib import Path
from types import SimpleNamespace

from rua_r04a.region_history import measure

p=Path('runs/3bd018bdec7144aa905f76dd3852f30b')
rows=list(map(json.loads,(p/'stream.jsonl').read_text().splitlines()))
ref=rows[0]['reference']
s=SimpleNamespace(run=p,stream_dir=p/'stream',subscriptions={ref:SimpleNamespace(log=rows)})
out=Path(os.environ['R04_OUTPUT'])
for cam in ('d415','d435'):
    # Same pixels at both cameras are distinct ROIs, not a correspondence.
    box=[507,235,527,255]
    result=measure(s,ref,cam,box)
    seq=result['samples']
    assert len(seq)==59
    assert [x['revision'] for x in seq]==[r['revision'] for r in rows if r['camera']==cam]
    for x in seq:
        assert x['valid_pixels']<=400 and x.get('dt_s',0)>=0
    assert not measure(s,ref,cam,box,result['cursor'])['samples']
    assert not result['action_snapshot'] and not result['executed']
    print(cam,len(seq),Counter(x['status'] for x in seq),sum(not x['same_camera_transform'] for x in seq[1:]),
          max(x['mean_abs_rgb'] for x in seq[1:]),seq[0]['rgb_median'],seq[-1]['rgb_median'])
    (out/(cam+'.json')).write_text(json.dumps(result,allow_nan=False))
for field,wrong in [('contacts',None),('time_s',-1),('evidence','0'),('state_id','0')]:
    original=rows[0][field]
    rows[0][field]=wrong
    try:
        measure(s,ref,'d415',box)
        raise AssertionError('accepted '+field)
    except ValueError as exc:
        print('rejected',field,str(exc))
    finally:
        rows[0][field]=original
