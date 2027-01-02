"""F328. Immutable crossing and ordinary histories. No controller or service."""
import os
import json
from pathlib import Path
from hashlib import sha256
from .gap_audit import records
from .drift_probe import frame
from .landing_area import LandingArea
from .follow import pixels


def inputs(tag):
    if not tag.startswith('F'):return records(tag)
    folder=Path(__file__).parent/tag
    obj=json.loads((folder/'report.json').read_bytes())
    d=Path('runs')/obj['run']
    manifest={k:v for v,k in (l.split('  ',1) for l in
                             (folder/'originals.sha256').read_text().splitlines())}
    def get(key):
        p=d/key
        b=p.read_bytes()
        assert manifest[str(p)]==sha256(b).hexdigest()
        return b
    return obj,d,get


def inspect(tag,watcher=LandingArea):
    h,p,get=inputs(tag)
    stages=json.loads(get('stages.json'))
    ops=json.loads(get('operations.json'))
    rt=list(map(json.loads,get('runtime.jsonl').splitlines()))
    assert rt[-1]['event']=='scheduler_closed' and not rt[-1]['unfinished']
    out=[]
    for v in rt:
        if v['event']!='motion_interval' or v['tool']!='place_on_support' or not v.get('attempt'):
            continue
        op,=[o for o in ops if o['attempt_id']==v['attempt']]
        if 'carry' not in op['stages']:continue
        leg,=[s for s in stages if s['label']=='carry' and s['initial_time']==v['start_s']]
        assert op['intent']==v['args']
        xy=[op['intent']['x_m'],op['intent']['y_m']]
        sid=op['observation_before']
        assert sid==op['intent']['snapshot_id']
        for suffix in ('.json','d415.png','d415.npy'):get(sid+suffix)
        f,at=frame(p,sid)
        assert at==v['start_s']
        observer=watcher(f,sid,at,leg['initial_tcp'],xy,leg['nominal_tcp'])
        views=[]
        for a in rt:
            if a['event'] not in ('early_exposure','stream_exposure'):continue
            pub=a['public']
            if pub['attempt_id']!=op['attempt_id'] or pub['phase']!='carry':continue
            key=pub['evidence_id']
            for file in ('source.json','d415.npz','d415.png'):get('feedback/'+key+'/'+file)
            image,meta=pixels(p,key)
            assert meta['public']==pub and a['call_id']==meta['call_id']==v['cid']
            view=observer.observe(image,key,pub['sim_s'],meta['T_base_tcp'])
            views.append(view)
        out.append(dict(operation=op['operation_number'],attempt=op['attempt_id'],xy=xy,
                        time_s=v['start_s'],views=views))
    return dict(tag=tag,run=p.name,rows=out)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF328'
    data=[inspect(t) for t in ('F326','F327','322','324','321','319','314','309')]
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),sources=data,
                     scope='Fixed raw D415 and FK histories. No action or outcome change.'),
                     allow_nan=False,indent=1))
