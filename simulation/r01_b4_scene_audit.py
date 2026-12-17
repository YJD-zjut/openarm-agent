"""Compare frozen RGB-D observations with oracle paths, never used for planning."""
import json
from pathlib import Path
root=Path('../../R01')
views=[json.loads((root/'b2'/name).read_text()) for name in ('base-summary.json','half-summary.json')]
oracle=json.loads((root/'b1/checked.json').read_text())['K1-10-32']['oracle']
assert set(views[0]['paths']) == set(views[1]['paths']) == set(oracle)
out={}
for name,o in oracle.items():
    pair=[]
    for v in views:
        x=v['paths'][name]
        alerts=x['alerts']['envelope']
        assert all(type(i)==int and 0<=i<x['samples'] for i in alerts)
        pair.append(dict(samples=x['samples'],detected=len(alerts),only_end=alerts==[x['samples']-1],unknown_centers=x['unknown_centers_by_camera']))
    out[name]=dict(oracle_hits=o['hit_samples'],camera_interpretations=pair)
for name in ('rrt','direct2','direct7','[0.0, 0.0, 0.08]'):
    assert out[name]['oracle_hits']==0
    assert all(x['only_end'] for x in out[name]['camera_interpretations'])
assert out['direct0']['oracle_hits']>0
print(json.dumps(out,sort_keys=True))
print('4 oracle-clear paths have shared terminal RGB-D conflict under both calibrations; no safe verdict')
