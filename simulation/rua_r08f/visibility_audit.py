"""F365. Reread simultaneous wrist exposures; never substitute another time."""
import json,os
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import numpy as np
from PIL import Image
from .gap_audit import records
from .packet import depth
from .wrist_transfer import Transfer
from .wrist_transfer_study import source
from .visibility_support import describe


def archived(n):
    root=Path(__file__).parent/f'F{n}'
    data=(root/'report.json').read_bytes()
    assert sha256(data).hexdigest()+f'  runs/r08-jobs/R08OF{n}/report.json' in (
        root/'originals.sha256').read_text().splitlines()
    return json.loads(data)['runs']


def corroborate(get,r,op,points,rgb,close,stages):
    key='feedback/'+r['stamp']+'/'
    meta=json.loads(get(key+'source.json'))
    y=meta['public']
    assert y['operation']==r['op'] and y['attempt_id']==op['attempt_id']
    assert y['sim_s']==r['at'] and y['evidence_id']==r['stamp'] and y['phase']==r['phase']
    if 'd435' not in meta['views']:return
    sha=meta['views']['d435']
    png=get(key+'d435.png')
    data=get(key+'d435.npz')
    assert sha256(png).hexdigest()==sha['png_sha256'] and sha256(data).hexdigest()==sha['packet_sha256']
    label='release' if r['phase'].startswith('withdraw') else r['phase']
    stage,=[v for v in stages if v['label']==label and
        op['actual_before']['sim_time']<=v['initial_time']<op['actual_after']['sim_time']]
    transfer=Transfer(points,rgb,close,stage['initial_tcp'])
    with np.load(BytesIO(data),allow_pickle=False) as p:
        f=(np.asarray(Image.open(BytesIO(png))),depth(p),p['T_base_camera'])
        z=transfer.compare(f,meta['T_base_tcp'],intr=p['K'])
    assert abs(z['shift_mm']-r['shift_mm'])<1.e-8
    return dict(**z,visible=describe(z))


def study(item,prior):
    tag=item['tag']
    h,d,get=records(tag)
    assert item['run']==d.name
    trace=list(map(json.loads,get('runtime.jsonl').splitlines()))
    active={e['sample']['evidence_id']:e['sample']for e in trace if e['event']=='landing_sample'}
    ops=json.loads(get('operations.json'))
    stages=json.loads(get('stages.json'))
    sources={}
    rows=[]
    for r in item['rows']:
        attempt=r['grasp']
        if attempt not in sources:
            op,=[v for v in ops if v['attempt_id']==attempt]
            sid,pts,rgb=source(get,op)
            close,=[s for s in stages if s['label']=='close' and
                op['actual_before']['sim_time']<=s['initial_time']<op['actual_after']['sim_time']]
            sources[attempt]=(sid,pts,rgb,close['actual_tcp'])
        sid,*info=sources[attempt]
        assert sid==r['wrist']
        wrist=corroborate(get,r,ops[r['op']-1],*info,stages)
        v=dict(stamp=r['stamp'],op=r['op'],at=r['at'],phase=r['phase'],before=r['optical'],
               chest=describe(r),wrist=wrist,active=r['stamp'] in active,
               chroma=r['moving']['chroma_cosine'])
        if r['phase']=='carry':
            x=prior[r['stamp']]
            assert x['at']==r['at']
            v['original_co_moving']=len(x['moving'])==1
            if v['active']:
                obs=active[r['stamp']]
                assert obs['sim_s']==v['at']
                v['active_co_moving']=len(obs.get('co_moving',[]))==1
                v['active_status']=obs['status']
        rows.append(v)
    assert set(active)=={a['stamp']for a in rows if a['active']}
    for a,b in zip(rows,item['rows'],strict=True):a['audit_only']=b['audit_only']
    return dict(tag=tag,run=d.name,rows=rows)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF365'
    prior={z['evidence']:z for r in archived(363) for w in r['rows'] for z in w['samples']}
    result=[study(s,prior) for s in archived(364)]
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),runs=result,
        model_calls=0,scope='Paired depth hypotheses. Empty hand controls, surviving frames, source '
                  'and live versus reconstructed optical evidence are distinct. No motion authority.'),
        indent=1,allow_nan=False))
