"""F374. Optical options first, independent physical and public-command audit second."""
from pathlib import Path
from time import monotonic_ns
import json,os,gzip,math
from io import BytesIO
from .gap_audit import records
from .landing_options import sample,carried
from .carry_change import AREA_STOP


def frozen(tag,associate=None):
    h,d,get=records(tag)
    calls=json.loads(get('events.json'))['calls']
    ops=json.loads(get('operations.json'))
    stages=json.loads(get('stages.json'))
    components=[(x['i'],c) for x in calls for c in x['result'].get('components',())]
    i,c=next((i,c)for i,c in components if c['result'].get('reason')==AREA_STOP)
    r=c['result']
    n=r['operation_number']
    o=ops[n-1]
    assert not h['controller_isolated'] and not h['exception']
    assert not any(a.get('execution_unknown') for a in ops)
    for k in ('source.json','d415.png','d415.npz','d435.npz'):
        get('feedback/'+r['feedback_end']['evidence_id']+'/'+k)
    args=(d,c['id'],r,o,ops[:n-1],stages)
    t=monotonic_ns()
    prediction=sample(*args,details=(details:=[]),associate=associate)
    elapsed=monotonic_ns()-t
    assert prediction
    original=next(v['result']['support_map'] for j,v in components if j<i and v['result'].get('support_map'))
    queries=[]
    for j,x in components:
        if j<=i:continue
        a=x['result']
        if x['tool']=='placement_probes':
            queries.extend((j,row['base_xy_m'],row['nominal_clear'],'probe') for row in a.get('rows',[])
                           if 'nominal_clear' in row)
        if a.get('attempt_id'):
            if x['tool']=='place_on_support':
                xy=[a['intent']['x_m'],a['intent']['y_m']]
                queries.append((j,xy,'carry' in a['stages'],'actual'))
            if a['stages']:break
    trial=sample(*args,associate=associate,alternatives=[q[1]for q in queries])
    compared=[]
    for (j,xy,result,kind),v in zip(queries,trial,strict=True):
        assert xy==v[:2]
        compared.append(dict(turn=j,kind=kind,xy=xy,nominal=result,estimate=v[2]))
    stop=o['actual_after']['sim_time']
    with gzip.GzipFile(fileobj=BytesIO(get('solve.jsonl.gz'))) as f:
        other=[v for line in f if (v:=json.loads(line))['target']=='block1' and abs(v['post_s']-stop)<1.e-7]
    other,=other
    assert other['run']==d.name
    def distances(view):
        return [1000*math.dist(v[:2],other['xyz_m'][:2]) for v in view['rows'] if v[-1]=='nominal']
    return dict(tag=tag,run=d.name,source=h['code'],turn=i,elapsed_ms=elapsed*1.e-6,
         old=original,public=prediction,trace=details,checked_later=compared,
         audit_only=dict(blue_xyz=other['xyz_m'],prior_center_gaps_mm=distances(original),
                         updated_center_gaps_mm=distances(prediction)))


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name in ('R08OF374','R08OF375')
    runs=[frozen(k,carried if job.name=='R08OF375' else None) for k in ('370','352','358')]
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),runs=runs,model_calls=0,
        scope='Same camera and pose at stop, later requests before nonzero arm motion. The world '
            'can still evolve. Distances to the other centre do not certify availability.'),
            indent=1,allow_nan=False))
