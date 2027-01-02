"""F363. Frozen sensing only; join independent millisecond evidence afterwards."""
from collections import Counter
from io import BytesIO
from pathlib import Path
import json,os,gzip
from time import perf_counter
import numpy as np
from model import axes
from .landing_archive import inputs,inspect
from .drift_probe import frame
from .follow import pixels
from .carry_pixels import CarryPixels
from .target_track import ASSOCIATION_M

TAGS=('F326','F327','322','324','321','319','314','309','F329','332','336',
      '337','F344','F350','351','352','357','358')


def measured(tag):
    h,d,get=inputs(tag)
    original=inspect(tag)
    phases=json.loads(get('stages.json'))
    ops=json.loads(get('operations.json'))
    out=[]
    for row in original['rows']:
        if not row['views']:continue
        op=ops[row['operation']-1]
        leg,=[s for s in phases if s['label']=='carry' and s['initial_time']==row['time_s']]
        sid=op['observation_before']
        src,start=frame(d,sid)
        assert start==row['time_s'] and op['attempt_id']==row['attempt']
        observer=CarryPixels(src,sid,start,leg['initial_tcp'])
        refs=[dict(index=tr.index,top=v['top'],rgb=v['rgb'],pixels=v['pixels'])
              for v,tr,_,_ in observer.patches]
        samples=[]
        for t in row['views']:
            obs,meta=pixels(d,t['evidence_id'])
            a=perf_counter()
            readings=observer.observe(obs,t['evidence_id'],t['sim_s'],meta['T_base_tcp'])
            elapsed=perf_counter()-a
            samples.append(dict(at=t['sim_s'],evidence=t['evidence_id'],
                         original_alarm=t['status'],previous_table=t['previous_table_observed'],
                         associated=[x['index']for x in t['candidates']],
                         moving=[i for i,_ in t.get('co_moving',[])],ms=1000*elapsed,readings=readings))
        out.append(dict(anchor=sid,operation=row['operation'],start=start,refs=refs,samples=samples))
    return dict(tag=tag,run=d.name,rows=out)


def reference(tag,data):
    # No optical decision in this function. Compare by physical position at
    # the calibrated anchor, including top height. Ambiguous matches abstain.
    h,d,get=inputs(tag)
    assert data['run']==d.name
    cfg=json.loads(get('config.json'))
    heights={}
    for i,(kind,dims) in enumerate(cfg['shapes09']):
        if kind=='box':heights['block'+str(i)]=dims[2]/2
    times={round(t*1000) for x in data['rows'] for t in [x['start']]+[r['at']for r in x['samples']]}
    needed={t:{} for t in times}
    with gzip.GzipFile(fileobj=BytesIO(get('solve.jsonl.gz'))) as stream:
        for line in stream:
            v=json.loads(line)
            t=round(1000*v['solve_s'])
            if t not in times:continue
            assert v['run']==d.name and abs(v['solve_s']-.001*t)<1.e-7
            name=v['target']
            assert name not in needed[t]
            hands={tuple(c['body']) for c in v['contacts'] if c['role']=='hand'}
            needed[t][name]=dict(center=v['xyz_m'],hand_pairs=len(hands),
                            table=any(c['role']=='table' for c in v['contacts']))
    for row in data['rows']:
        first=needed[round(row['start']*1000)]
        for v in row['refs']:
            choices=[name for name in heights if name in first and
                     np.linalg.norm(np.subtract(v['top'],first[name]['center'])-
                                    axes[:,2]*heights[name])<=ASSOCIATION_M]
            v['matched']=choices[0] if len(choices)==1 else None
        names=Counter(v['matched'] for v in row['refs'])
        for r in row['samples']:
            sample=needed[round(r['at']*1000)]
            r['pad_targets']=[k for k,v in sample.items()if v['hand_pairs']==2 and not v['table']]
            r['solved_targets']=len(sample)
            for a in r['readings']:
                v,=[v for v in row['refs'] if v['index']==a['index']]
                k=v['matched']
                if k is None or k not in sample or names[k]!=1:continue
                a['sealed']=dict(name=k,**sample[k],delta_mm=1000*float(
                    np.linalg.norm(np.subtract(sample[k]['center'],first[k]['center']))))
    return data


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name=='R08OF363'
    runs=[]
    for tag in TAGS:
        trial=measured(tag)
        record=reference(tag,trial)
        (job/(tag+'.json')).write_text(json.dumps(record,allow_nan=False,indent=1))
        runs.append(record)
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),runs=runs,model_calls=0,
          scope='Hypothesis consistency on initial visible top pixels versus optical depth and RGB. '
                'Physical poses used only for independent post-hoc checks. No clearance or grasp label.'),
          allow_nan=False,indent=1))
