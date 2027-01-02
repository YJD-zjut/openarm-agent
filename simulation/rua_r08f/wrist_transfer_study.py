"""F364. Frozen wrist masks to actual in-motion frames. No dispatch."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import os,json
from time import monotonic_ns
import numpy as np
from PIL import Image
from general09 import patches
from .cell_view import exact
from .gap_audit import records
from .optical_grip_study import verdicts
from .follow import pixels
from .wrist_transfer import Transfer,wrist_points

TAGS=('351','352','357','358','336','337','322','324','309','314')
PHASES=('carry','lift','lower','withdraw_vertical','withdraw')


def source(get,op):
    a=op['alignment']
    sid,item=a['snapshot_id'],a['estimate']['d435']
    h=json.loads(get(sid+'.json'))
    assert h['snapshot_id']==sid and h['sim_time']==h['frames']['d435']['sim_time']
    assert op['actual_before']['sim_time']<=h['sim_time']<op['actual_after']['sim_time']
    f=(np.asarray(Image.open(BytesIO(get(sid+'d435.png')))),
       np.load(BytesIO(get(sid+'d435.npy')),allow_pickle=False),
       np.asarray(h['frames']['d435']['T_base_optical']))
    views=patches(f,'d435',members=(masks:=[]))
    assert exact(views,json.loads(get(sid+'.surfaces.json'))['d435'])
    i,=[j for j,v in enumerate(views) if exact(v,item)]
    return sid,wrist_points(f,masks[i],item),item['rgb']


def observations(tag):
    h,d,get=records(tag)
    trace=list(map(json.loads,get('runtime.jsonl').splitlines()))
    stages=json.loads(get('stages.json'))
    operations=json.loads(get('operations.json'))
    latest=None
    rows=[]
    skipped=[]
    for op in operations:
        a,b=(op[k]['sim_time'] for k in ('actual_before','actual_after'))
        segments=[s for s in stages if a<=s['initial_time']<b]
        if op['tool']=='execute_grasp_attempt':
            latest=None
            if 'close' in op['stages'] and 'lift' in op['stages']:
                close,=[s for s in segments if s['label']=='close']
                latest=(*source(get,op),close['actual_tcp'],op['attempt_id'])
        elif op['tool']!='place_on_support':
            latest=None
        for s in segments:
            phase=s['label']
            if phase not in PHASES:continue
            if latest is None:
                skipped.append([op['operation_number'],phase])
                continue
            sid,pts,rgb,closed,attempt=latest
            origin=s['initial_tcp']
            if phase.startswith('withdraw'):
                release,=[v for v in segments if v['label']=='release']
                origin=release['initial_tcp']
            probe=Transfer(pts,rgb,closed,origin)
            for event in trace:
                if event['event'] not in ('early_exposure','stream_exposure'):continue
                y=event['public']
                if y['attempt_id']!=op['attempt_id'] or y['phase']!=phase:continue
                at=y['sim_s']
                if not s['initial_time']+.0001<at<=s['finished_time']+1.e-7:continue
                key=y['evidence_id']
                path='feedback/'+key+'/'
                for name in ('source.json','d415.npz','d415.png'):get(path+name)
                f,meta=pixels(d,key)
                assert meta['public']==y and meta['call_id']==event['call_id']
                begin=monotonic_ns()
                result=probe.compare(f,meta['T_base_tcp'])
                elapsed=monotonic_ns()-begin
                rows.append(dict(phase=phase,op=op['operation_number'],at=at,wrist=sid,
                            grasp=attempt,stamp=key,compute_ns=elapsed,**result))
        if 'release' in op['stages']:latest=None
    assert len(rows)==len(set(v['stamp'] for v in rows))
    return dict(tag=tag,run=d.name,rows=rows,skipped=skipped)


def study(tag):
    s=observations(tag)
    rows=s['rows']
    s['sensor_sha256']=sha256(json.dumps(rows,sort_keys=True,allow_nan=False).encode()).hexdigest()
    verdicts(tag,rows)
    return s


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF364'
    out=[]
    for tag in TAGS:
        s=study(tag)
        (job/(tag+'.json')).write_text(json.dumps(s,indent=1,allow_nan=False))
        out.append(s)
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),runs=out,
        model_calls=0,scope='Only public RGB-D+FK to fit the two hypotheses. audit_only is appended '
          'from solve rows after measurement. No control change, no grasp or identity classifier.'),
          allow_nan=False,indent=1))
