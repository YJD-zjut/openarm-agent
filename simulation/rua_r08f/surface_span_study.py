"""F377. Read-only comparison of confirmed post-lift and post-place exposures."""
from pathlib import Path
from time import perf_counter
import gzip,io,json,math,os
from collections import defaultdict
from rua_r08m.foundation.controls import check_sensor
from .surface_span import ends,measure
from .gap_audit import records


def optical(tag,*,grid=False):
    h,d,get=records(tag)
    ops=json.loads(get('operations.json'))
    receipts={}
    rows=[]
    for call in json.loads(get('events.json'))['calls']:
        for c in call['result'].get('components',[]):
            key=c['id']
            r=c['result']
            assert key not in receipts
            receipts[key]=r
            if not r.get('attempt_id'):continue
            n=r['operation_number']
            op=ops[n-1]
            assert op['attempt_id']==r['attempt_id'] and n==op['operation_number']
            if c['tool']!='place_on_support' or r['status']!='completed':continue
            bound=ends(receipts,key)
            if not bound:
                rows.append(dict(place=n,cid=key,missing_pair=True))
                continue
            before,after=(v['feedback_end'] for _,v in bound)
            for b in (before,after):
                assert abs(ops[b['operation']-1]['actual_after']['sim_time']-b['sim_s'])<1.e-6
                for file in ('source.json','d415.npz','d415.png'):
                    get('feedback/'+b['evidence_id']+'/'+file)
            trace=[]
            start=perf_counter()
            report=measure(d,bound,details=trace,grid=grid)
            cost=perf_counter()-start
            check_sensor(report)
            rows.append(dict(lift=before['operation'],place=n,cid=key,turn=call['i'],
                             stamps=[before['sim_s'],after['sim_s']],seen=report,matched=trace,
                             elapsed_ms=1000*cost))
    return dict(tag=tag,run=d.name,pairs=rows)


def reference(case):
    """Privileged audit only AFTER optical report is fixed. Compare both objects."""
    h,d,get=records(case['tag'])
    assert d.name==case['run']
    wanted={round(t*1000) for r in case['pairs'] for t in r.get('stamps',())}
    if not wanted:return
    states=defaultdict(dict)
    with gzip.GzipFile(fileobj=io.BytesIO(get('solve.jsonl.gz'))) as f:
        for line in f:
            t=round(float(line.split(b'"solve_s":',1)[1].split(b',',1)[0])*1000)
            if t not in wanted:continue
            a=json.loads(line)
            assert a['run']==d.name and abs(a['solve_s']-t*.001)<1.e-7
            assert a['target'] not in states[t] and a['frame']=='world'
            states[t][a['target']]=[1000*z for z in a['xyz_m']]
    for r in case['pairs']:
        if 'stamps' not in r:continue
        a,b=[states[round(t*1000)] for t in r['stamps']]
        assert a.keys()==b.keys() and len(a)==2
        r['offline_only']={k:dict(before_mm=a[k],after_mm=b[k],
                  xy_shift_mm=math.dist(a[k][:2],b[k][:2])) for k in a}
        for v in r['matched']:
            j,k=[min(ref,key=lambda i:math.dist(ref[i][:2],v[n][:2]))
                 for n,ref in [('first_mm',a),('second_mm',b)]]
            v.update(nearest=[j,k],xy_errors_mm=[math.dist(a[j][:2],v['first_mm'][:2]),
                                                 math.dist(b[k][:2],v['second_mm'][:2])])


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert job.name=='R08OF377' and __debug__
    tags=[p.name[2:] for p in sorted(Path(__file__).parent.glob('OF[23][0-9][0-9]'))
          if 'OF271'<=p.name<='OF376']
    trials=[optical(t) for t in tags]
    assert len(trials)==27
    with (job/'optical.json').open('x') as f:
        json.dump(trials,f,allow_nan=False)
    for case in trials:reference(case)
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),trials=trials,
        scope='Bound after-return frames only. Lower/higher z at lift can be read in the independent '
              'solve comparison but not in the matching pipeline. No causal, grip or contact inference.'),
        indent=1,allow_nan=False))
