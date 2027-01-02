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


def confirm_pair(views,c):
    from .target_track import ASSOCIATION_M
    import math
    w=c['first_sample']
    a,=[i for i,v in enumerate(views) if v['evidence_id']==w['evidence_id']]
    b,=[i for i,v in enumerate(views) if v['evidence_id']==c['evidence_id']]
    assert b==a+1 and views[a]['sim_s']==w['at_s']<c['at_s']==views[b]['sim_s']
    assert math.dist(c['after_mm'],w['center_mm'])<=1000*ASSOCIATION_M+.2 # 0.1 mm optical export
    for v in (views[a],views[b]):
        assert len(v['co_moving'])==1 and v['co_moving'][0][0]!=c['source_index']
        assert sum(z['index']==c['source_index'] for z in v['candidates'])==1
    assert views[a]['co_moving'][0][0]==views[b]['co_moving'][0][0]


def inspect(tag,watcher=LandingArea,*,history=False,report_tracks=False):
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
        if history:
            from .scene_history import History
            observer.history=History(observer,f,at,report_tracks=report_tracks)
            reference=watcher(f,sid,at,leg['initial_tcp'],xy,leg['nominal_tcp'])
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
            if history:
                assert view==reference.observe(image,key,pub['sim_s'],meta['T_base_tcp'])
            views.append(view)
        out.append(dict(operation=op['operation_number'],attempt=op['attempt_id'],xy=xy,
                        time_s=v['start_s'],views=views))
        if history:
            from .scene_history import read_png
            from rua_r08m.foundation.signals import recall
            notice,info=observer.history.summarize(lambda key:read_png(p,sid,key))
            for c in (notice or {}).get('changes',[]):
                k=c['evidence_id']
                old=recall(p,k,'d415')
                assert old['attempt_id']==op['attempt_id'] and old['sim_s']==c['at_s']
                assert not old['executed'] and not old['action_snapshot']
                if c.get('first_sample'):
                    assert report_tracks
                    confirm_pair(views,c)
                else:
                    assert any(z['evidence_id']==k and (c['source_index'] in [q[0] for q in z['other_changes']])
                               for z in views)
            out[-1].update(history=notice,info=info)
    return dict(tag=tag,run=p.name,rows=out)


if __name__=='__main__':
    job=Path(os.environ['R04_OUTPUT'])
    assert __debug__ and job.name in ('R08OF328','R08OF335')
    memory=job.name=='R08OF335'
    tags=('F326','F327','322','324','321','319','314','309')
    if memory:tags+=('F329','332')
    data=[inspect(t,history=memory) for t in tags]
    print(json.dumps(dict(job=job.name,code=(job/'code').read_text().strip(),sources=data,
                     scope='Fixed raw D415 and FK histories. No action or outcome change.'),
                     allow_nan=False,indent=1))
