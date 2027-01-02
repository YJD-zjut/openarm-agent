"""F379. Visible cells in a common calibrated frame. No controller or live actor."""
from hashlib import sha256
from pathlib import Path
import json,os
from .cell_view import exact
from .surface_span_study import optical


def study(job):
    folder=Path(__file__).parent/'F377'
    data=(folder/'report.json').read_bytes()
    digest=sha256(data).hexdigest()
    assert digest+'  runs/r08-jobs/R08OF377/report.json' in (folder/'originals.sha256').read_text().splitlines()
    trials=[]
    for ref in json.loads(data)['trials']:
        case=optical(ref['tag'],grid=True)
        assert case['run']==ref['run']
        for prev,now in zip(ref['pairs'],case['pairs'],strict=True):
            if prev.get('missing_pair'):
                assert prev==now
                continue
            assert all(exact(prev[k],now[k]) for k in ('cid','turn','stamps','lift','place'))
            assert bool(prev['seen'])==bool(now['seen'])
            if now['seen']:
                assert exact(now['seen']['endpoints'],prev['seen']['endpoints'])
            for a,b in zip(prev['matched'],now['matched'],strict=True):
                assert exact({k:a[k] for k in b if k in a},{k:b[k] for k in b if k in a})
                for site,key in (('old_footprint','top_to_table_cells'),('new_footprint','table_to_top_cells')):
                    x=b[site]
                    assert 0<=x[key]<=x['seen_other_time']<=x['top_cells']
            assert sum(v['detected'] for v in now['matched'])==len((now['seen'] or {}).get('comparisons',[]))
        trials.append(case)
    return dict(job=job.name,code=(job/'code').read_text().strip(),baseline=digest,trials=trials,
       scope='Calibrated D415. Count top to table and table to top on the same support grid. '
             'Unseen cells never count. Historical comparison only; no cause or claim of free space.')


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert job.name=='R08OF379' and __debug__
    print(json.dumps(study(job),indent=1,allow_nan=False))
