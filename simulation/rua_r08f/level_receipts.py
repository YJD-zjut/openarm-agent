"""F356. Count the exact next observation with the alternative map. No actor."""
from pathlib import Path
from hashlib import sha256
from time import monotonic
import json,os
from rua_r08m.foundation.controls import check_sensor
from .observed_audit import data,count
from .observed_sweep import level_preview


def compare(old):
    for r in old['runs'][:2]:
        tag=r['tag']
        assert tag in ('351','352')
        for h,d,call,c,row in data(tag):
            op=row['operation']
            source,=[v for v in r['cases'] if v['op']==op]
            receipt=c['result']
            assert receipt['support_map']==row['view']
            assert r['run']==d.name and row['attempt']==source['attempt']
            from .gap_audit import records
            get=records(tag)[2]
            motion=json.loads(get('operations.json'))[op-1]
            wrist=motion['alignment']['estimate']['d435']
            close,=[s for s in json.loads(get('stages.json')) if s['label']=='close' and
                    motion['actual_before']['sim_time']<=s['initial_time']<motion['actual_after']['sim_time']]
            t=monotonic()
            draft=level_preview(d,c['id'],receipt,close,wrist)
            elapsed=monotonic()-t
            check_sensor(draft)
            assert draft['source']==source['source']
            for v,w in zip(draft['rows'],source['sampled'],strict=True):
                assert v[:2]==w['xy'] and v[-1]==w['box']
                assert draft['each_window_level_raised_unknown']==[w[k] for k in ('level','raised','unknown')]
            delta=count(tag,call,draft)
            yield dict(tag=tag,op=op,attempt=row['attempt'],result=draft,
                       original_points=len(row['view']['rows']),seconds=elapsed,**delta)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF356'
    root=Path(__file__).parent/'F355'
    prior=(root/'report.json').read_bytes()
    sha=sha256(prior).hexdigest()
    assert sha+'  runs/r08-jobs/R08OF355/report.json' in (root/'originals.sha256').read_text().splitlines()
    reports=list(compare(json.loads(prior)))
    assert len(reports)==4
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),prior=sha,
         model_calls=0,cases=reports,scope='First following request only. Same images, tools and other '
         'measurements. Not a latency estimate or a physical result.'),indent=1,allow_nan=False))
